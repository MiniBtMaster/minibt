"""desk ↔ ``minibt.lab`` 的桥接层（M1）

职责只有三件，**不写任何统计逻辑**（逻辑都在 ``minibt.lab`` 里）：

1. 把前端 / REST 的 JSON 参数**校验并转成 DataFrame / Series**；
2. 调 ``minibt.lab`` 的对应函数；
3. 把结果压成**安全 JSON**（NaN → null，numpy → python，曲线最多 5000 点）。

所有函数都可以在**不启动窗口**的情况下直接调用（单元测试就这么测 ✓）::

    from minibt.desk import lab_api
    lab_api.dispatch('lab_factor', {'data': {'path': 'x.csv'},
                                    'factor': 'rsi14', 'price': 'close'})

端点清单在 :data:`ENDPOINTS` 里（`minibt desk --check` 会把它打出来）。
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import base64
import io
import re
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

__all__ = ['ENDPOINTS', 'names', 'describe', 'default_root',
           'pipeline_root', 'param_specs_to_ranges', 'load_frame',
           'series_of', 'factor_eval', 'factor_corr', 'columns',
           'indicator_catalog', 'indicator_probe', 'overfit',
           'scan_plateau', 'walkforward', 'gate_check', 'pipeline_status',
           'ledger', 'wizard', 'WIZARD_STAGES', 'charts', 'chart_html',
           'CHART_TITLES', 'portfolio_run', 'workflow_run', 'overview',
           'verdict', 'optimize_options', 'allocation_run', 'signal_study',
           'job_queue', 'apply_run', 'notebook_action', 'dispatch']

#: 端点表：命令名 → ``{label, fields, doc}``（前端菜单 / `--check` 共用 ✓）
ENDPOINTS: dict[str, dict] = {
    'lab_factor': {
        'label': '因子评估',
        'fields': ('data', 'factor|factors'),
        'doc': 'IC / ICIR / 分层收益 / 衰减 / 换手（evaluate_factor）',
    },
    'lab_factor_corr': {
        'label': '因子相关性',
        'fields': ('data', 'columns|factors'),
        'doc': '相关系数矩阵 + 高相关因子对（factor_correlation）',
    },
    'lab_factor_combine': {
        'label': '多因子合成',
        'fields': ('data', 'factors'),
        'doc': 'IC / ICIR / 等权合成因子，输出合成分数 / 权重 / 样本外摘要',
    },
    'lab_allocation': {
        'label': '多策略分配',
        'fields': ('returns|run_ids',),
        'doc': ('等权 / 逆波动 / 最小风险 / 最大收益·效用·夏普 / 风险平价 / '
                '最大分散 / 基准跟踪 / HRP / HERC / Schur / NCO / 自定义 + '
                '资产上下限 / 换手上限 / 交易成本 / 快照'),
    },
    'lab_apply_run': {
        'label': 'Apply run 恢复',
        'fields': ('run_id|version_id', 'workspace'),
        'doc': ('把历史 run / 快照的参数、上游绑定、项目源码还原为可编辑状态；'
                '返回 diff / 冲突 / 额外与二进制文件，不静默覆盖'),
    },
    'lab_signal_study': {
        'label': 'Signal 因子研究',
        'fields': ('data', 'expression|factors'),
        'doc': ('安全表达式 / 多因子（训练段 IC 加权）→ 训练/验证/测试 '
                'purge 切分 + Rank IC / ICIR / 分位收益 / 多空组合 / 快照'),
    },
    'lab_columns': {
        'label': '数据列探针',
        'fields': ('data',),
        'doc': '列名 / 数值列 / 行数 / 起止时间（给因子页填下拉 ✓）',
    },
    'lab_local_data': {
        'label': '本地数据列表',
        'fields': (),
        'doc': '本地图表的 CSV 列表 + 通达信周期（多合约选择用）',
    },
    'lab_local_tdx': {
        'label': '通达信数据列表',
        'fields': ('period',),
        'doc': '按日线 / 5 分钟 / 1 分钟分页查通达信合约',
    },
    'lab_job_start': {
        'label': '启动后台任务',
        'fields': ('name', 'payload'),
        'doc': '长任务放入后台线程，返回 job_id',
    },
    'lab_job_status': {
        'label': '后台任务状态',
        'fields': ('id',),
        'doc': '查询任务状态 / 结果 / 错误',
    },
    'lab_job_cancel': {
        'label': '取消后台任务',
        'fields': ('id',),
        'doc': '请求取消任务',
    },
    'lab_job_queue': {
        'label': '研究任务队列',
        'fields': ('action',),
        'doc': '队列列表 / 恢复 / 取消 / 清空 / 并发与内存预算配置',
    },
    'lab_notebook': {
        'label': '研究 Notebook',
        'fields': ('action',),
        'doc': ('保存 cell 代码 / 输出；隔离子进程运行；绑定 run 参数；'
                '抽取为个人指标 / 策略'),
    },
    'lab_contract_info': {
        'label': '合约参数',
        'fields': ('data',),
        'doc': '读取 price_tick / volume_multiple 等合约元数据',
    },
    'lab_indicator_catalog': {
        'label': '因子指标目录',
        'fields': (),
        'doc': 'minibt 内置指标（key / 参数 / 主副图），给因子页选择器用',
    },
    'lab_indicator_probe': {
        'label': '因子指标探针',
        'fields': ('data', 'key'),
        'doc': '先算一次指标：IndSeries → 直接做因子；IndFrame → 返回可选 Line',
    },
    'lab_overfit': {
        'label': '过拟合检验',
        'fields': ('returns',),
        'doc': 'PSR / DSR / PBO / bootstrap（deflated_sharpe_ratio + pbo_cscv）',
    },
    'lab_scan': {
        'label': '参数扫描分析',
        'fields': ('scan',),
        'doc': '参数平原 / 尖峰判定（ScanTable.plateau）',
    },
    'lab_walkforward': {
        'label': 'Walk-forward',
        'fields': ('train', 'test'),
        'doc': '滚动切窗 + 样本外拼接 + 参数稳定性（walk_forward）',
    },
    'lab_lookahead': {
        'label': '未来函数检查',
        'fields': ('file|spec', 'data|frames'),
        'doc': '截断数据重跑对照净值 / 持仓 / 交易，检查策略代码是否读取未来数据',
    },
    'lab_snapshot': {
        'label': '研究快照库',
        'fields': ('action', 'version_id|run_id'),
        'doc': '不可变快照：publish / list / get / pin / unpin / delete_impact / delete / verify',
    },
    'lab_gate': {
        'label': '阶段门槛',
        'fields': ('stage', 'metrics'),
        'doc': '回测 / 稳健性 / 模拟 / 实盘门槛（check_stage）',
    },
    'lab_pipeline': {
        'label': '流水线状态',
        'fields': (),
        'doc': '五阶段状态 / 是否可进入下一步（Pipeline）',
    },
    'lab_ledger': {
        'label': '实验台账',
        'fields': ('action',),
        'doc': 'list / add / compare / manifest（Ledger）',
    },
    'lab_wizard': {
        'label': '发布向导',
        'fields': ('action',),
        'doc': '五阶段状态 / 一键检查 / 风险预算表（M6）',
    },
    'lab_charts': {
        'label': '因子图表',
        'fields': ('data',),
        'doc': '面板因子 7 张图（pylightcharts，HTML 文件 / desk 内嵌）',
    },
    'lab_analyze': {
        'label': '合并因子分析',
        'fields': ('data', 'factors'),
        'doc': '多合约 / 多因子 / 多持有期：评估报告 + 每个因子一组图',
    },
    'lab_summary': {
        'label': '汇总累计收益图',
        'fields': ('data', 'factors'),
        'doc': '合约 × 因子 × 分组（Group1..N）的累计收益汇总图',
    },
    'lab_strategy_backtest': {
        'label': '生成策略并回测',
        'fields': ('spec',),
        'doc': '因子分析 → 生成 minibt Strategy → Bt 回测 / 产物',
    },
    'lab_strategy_optimize': {
        'label': '信号参数优化',
        'fields': ('spec',),
        'doc': '生成指标信号 → signal_backtest(optimize) Cython 快速参数优化',
    },
    'lab_optimize_options': {
        'label': '优化器选项',
        'fields': (),
        'doc': 'OPTTargetType / sampler / pruner 候选与默认值',
    },
    'lab_roll': {
        'label': '连续合约',
        'fields': ('contracts',),
        'doc': '按成交量选主力 + 换月拼接 / 复权，输出连续 CSV',
    },
    'lab_library': {
        'label': '因子 / 策略库',
        'fields': ('action',),
        'doc': '保存 / 列出 / 删除 / 取出因子或生成策略 spec',
    },
    'lab_signal': {
        'label': '最新信号 / 建议仓位',
        'fields': ('spec',),
        'doc': '按生成策略的最新因子 / 合成信号给出目标仓位与建议手数',
    },
    'lab_candidates': {
        'label': '发布候选',
        'fields': ('action',),
        'doc': '候选实验列表 / 加入 / 移除 / 实盘前检查',
    },
    'lab_templates': {
        'label': '实验模板',
        'fields': ('action',),
        'doc': '保存 / 列出 / 套用生成策略 spec 模板',
    },
    'lab_gpg': {
        'label': 'GPG 签名 / 公钥',
        'fields': ('action',),
        'doc': 'GPG 签名、验签、公钥导入导出',
    },
    'lab_report': {
        'label': '自动研究报告',
        'fields': ('run_id',),
        'doc': '从台账记录生成 Markdown 研究报告',
    },
    'lab_reproduce': {
        'label': '一键复现实验',
        'fields': ('run_id',),
        'doc': '从台账记录找到生成策略 spec，重新跑 Bt 回测',
    },
    'lab_batch': {
        'label': '批量实验',
        'fields': ('specs',),
        'doc': '按多个 horizon / 参数组合批量跑生成策略回测',
    },
    'lab_verdict': {
        'label': '下游综合判定',
        'fields': ('backtest', 'overfit', 'scan', 'walkforward'),
        'doc': '回测 + DSR/PBO + 参数平原 + WF 样本外的综合结论',
    },
    'lab_portfolio': {
        'label': '组合回测',
        'fields': ('data',),
        'doc': 'TopkDropout 组合回测 → 指标 / 图 7 / 台账',
    },
    'lab_workflow': {
        'label': '工作流',
        'fields': ('config',),
        'doc': '一条配置跑完：数据→特征→信号→组合→报告→台账',
    },
}

#: 曲线类结果最多返回多少点（避免单个补丁过大 ✓）
MAX_POINTS = 5000
#: PBO 的 logits 列表最多返回多少（调试用，别撑爆补丁 ✓）
MAX_LOGITS = 60


def names() -> list[str]:
    """全部端点命令名（顺序固定 ✓）"""
    return list(ENDPOINTS)


def describe() -> list[dict]:
    """端点说明（`--check` / 前端「策略实验室」菜单用 ✓）"""
    return [{'cmd': cmd, 'label': info['label'], 'fields': list(info['fields']),
             'doc': info['doc']} for cmd, info in ENDPOINTS.items()]


def default_root() -> str:
    """台账 / 流水线的默认目录：与生成策略同一个 ``strategy-lab`` ✓"""
    return pipeline_root()


def pipeline_root() -> str:
    """生成策略 / 回测 / 优化产物的默认目录 ✓

    ``~/.minibt/personal/strategy-lab``；可用 ``MINIBT_STRATEGY_DIR``
    覆盖（测试 / 多工作区）。
    """
    override = os.environ.get('MINIBT_STRATEGY_DIR')
    if override:
        return os.path.abspath(os.path.expanduser(override))
    return os.path.join(os.path.expanduser('~'), '.minibt', 'personal',
                        'strategy-lab')


def _strategy_slug(name: str) -> str:
    """策略名 → 文件夹名（保留中文，去掉路径非法字符）✓"""
    text = re.sub(r'[<>:"/\|?*\s]+', '_', str(name or 'strategy')).strip('._')
    text = text[:60] or 'strategy'
    return text


def _strategy_dir(payload: dict, spec, raw: dict) -> Path:
    """按「策略名-序号」复用 / 创建生成目录 ✓

    * 同一份 spec（合约 / 因子 / 参数都没变）→ 复用原目录；
    * 重新选择合约或因子后再生成 → 新序号目录；
    * 显式传 ``root`` 时直接用该目录（测试 / 脚本指定路径）。
    """
    explicit = payload.get('root')
    if explicit:
        folder = Path(explicit)
        folder.mkdir(parents=True, exist_ok=True)
        return folder
    base = Path(pipeline_root())
    base.mkdir(parents=True, exist_ok=True)
    slug = _strategy_slug(raw.get('name') or spec.name)
    # 只按策略身份（合约 / 因子 / 周期）判断是否复用目录；
    # 只改「◎ 优化参数」不应新建文件夹 ✓
    identity = {key: value for key, value in raw.items()
                if key not in ('optimize', 'param_specs')}
    signature = hashlib.sha1(
        json.dumps(identity, sort_keys=True, default=str).encode('utf-8')
    ).hexdigest()
    folders = []
    for child in base.glob(f'{slug}-*'):
        if not child.is_dir():
            continue
        manifest = child / '.strategy.json'
        if manifest.is_file():
            try:
                saved = json.loads(manifest.read_text(encoding='utf-8'))
                if saved.get('signature') == signature:
                    return child
            except (OSError, json.JSONDecodeError):            # noqa: PERF203
                pass
        suffix = child.name[len(slug) + 1:]
        if suffix.isdigit():
            folders.append(int(suffix))
    sequence = max(folders, default=0) + 1
    folder = base / f'{slug}-{sequence:03d}'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / '.strategy.json').write_text(json.dumps({
        'name': spec.name,
        'slug': slug,
        'sequence': sequence,
        'signature': signature,
        'spec': raw,
        'created_at': datetime.now().isoformat(timespec='seconds'),
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    return folder


# ---------------------------------------------------------------------------
# 序列化 / 数据装载
# ---------------------------------------------------------------------------
def _safe(value):
    """递归转成 JSON 安全值（NaN / inf → None，numpy → python ✓）"""
    if isinstance(value, dict):
        return {str(key): _safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_safe(item) for item in value]
    if isinstance(value, np.ndarray):
        # ★ 不能直接交给 protocol 的 `json.dumps(default=str)`：
        #   ndarray 会被 str() 成 "[[1. 0.2] ...]"，前端拿到的是字符串，
        #   执行 `matrix.map(...)` 就报 `t.map is not a function` ✗
        return [_safe(item) for item in value.tolist()]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, pd.Series):
        return [_safe(item) for item in value.to_numpy()]
    if isinstance(value, pd.DataFrame):
        return [_safe(item) for item in value.to_dict(orient='records')]
    if value is pd.NaT:
        return None
    return value


def _local_path(name: str) -> str:
    """``LocalDatas`` 名字 → CSV 路径（找不到 → ``''``）"""
    try:
        from .research import _local_data_path
        return _local_data_path(name)
    except Exception:                                            # noqa: BLE001
        return ''


def _read_table(path: str) -> pd.DataFrame:
    path = str(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(f'找不到数据文件：{path}')
    if path.lower().endswith(('.parquet', '.pq')):
        return pd.read_parquet(path)
    try:
        from ..data.tdx import is_tdx_file, read_tdx
        if is_tdx_file(path):
            return read_tdx(path)
    except Exception:                                            # noqa: BLE001
        pass
    return pd.read_csv(path)


def _frame_from(source) -> pd.DataFrame:
    if isinstance(source, pd.DataFrame):
        return source.copy()
    if isinstance(source, dict):
        for key in ('rows', 'records'):
            if isinstance(source.get(key), list):
                return pd.DataFrame(source[key])
        for key in ('path', 'file', 'csv'):
            if source.get(key):
                return _read_table(str(source[key]))
        if source.get('name'):
            path = _local_path(str(source['name']))
            if not path:
                raise FileNotFoundError(f'找不到本地数据：{source["name"]}')
            return _read_table(path)
        if source.get('data'):
            return _frame_from(source['data'])
        raise ValueError('数据源要写 {path} / {name} / {rows} 之一')
    if isinstance(source, str):
        if os.path.isfile(source):
            return _read_table(source)
        path = _local_path(source)
        if not path:
            raise FileNotFoundError(f'既不是文件，也不是本地数据名：{source}')
        return _read_table(path)
    raise TypeError(f'不支持的数据源：{type(source).__name__}')


_TIME_COLUMNS = ('datetime', 'date_time', 'tradetime', 'timestamp', 'date', 'time')


def load_frame(source) -> pd.DataFrame:
    """任意数据源 → DataFrame（有 time 列就当索引并排序 ✓）

    Args:
        source: ``{'path': ...}`` / ``{'name': 'LocalDatas.test'}`` /
            ``{'rows': [{...}]}`` / 路径字符串 / 已存在的 DataFrame

    Returns:
        DataFrame（时间列已设为索引；没有时间列则用 RangeIndex）
    """
    frame = _frame_from(source)
    if frame.empty:
        raise ValueError('数据为空')
    for column in _TIME_COLUMNS:
        if column not in frame.columns:
            continue
        times = pd.to_datetime(frame[column], errors='coerce')
        if times.notna().sum() == 0:
            continue
        frame = frame.drop(columns=[column])
        frame.index = pd.Index(times, name='datetime')
        frame = frame.sort_index()
        break
    return frame


def series_of(spec, frame: pd.DataFrame | None = None,
              column: str | None = None, label: str = 'values') -> pd.Series:
    """把参数里的「序列」解析成 Series ✓

    支持四种写法：

    * 直接列表：``[0.01, -0.02, ...]``
    * ``{'values': [...]}``
    * 列名：``'rsi14'``（给了 ``frame`` 就取列 ✓）
    * 数据源 + 列：``{'data': {'path': ...}, 'column': 'close'}``
    """
    if spec is None:
        raise ValueError(f'缺少 {label}')
    if isinstance(spec, pd.Series):
        return spec.astype(float)
    if isinstance(spec, (list, tuple, np.ndarray)):
        return pd.Series(np.asarray(spec, dtype=float), name=label)
    if isinstance(spec, dict):
        if 'values' in spec:
            return pd.Series(np.asarray(spec['values'], dtype=float), name=label)
        if spec.get('column'):
            column = str(spec['column'])
        spec = spec.get('data') or spec.get('source') or spec.get('path')
        if spec is None:
            raise ValueError(f'{label} 缺少 values / data')
    if isinstance(spec, str) and frame is not None and spec in frame.columns:
        return frame[spec].astype(float).rename(spec)
    parent = frame if frame is not None else load_frame(spec)
    if column:
        if column not in parent.columns:
            raise ValueError(f'列 {column!r} 不在 {list(parent.columns)}')
        return parent[column].astype(float).rename(column)
    numeric = parent.select_dtypes(include='number')
    if numeric.shape[1] != 1:
        raise ValueError(f'{label} 有多列，请用 column= 指定：{list(parent.columns)}')
    return numeric.iloc[:, 0].astype(float).rename(numeric.columns[0])


def _series_map(series: pd.Series) -> dict:
    """``{下标: 值}``（保留档位 / horizon，NaN → None ✓）"""
    out = {}
    for key, value in series.items():
        try:
            number = float(value)
        except (TypeError, ValueError):
            out[str(key)] = None
            continue
        out[str(key)] = number if math.isfinite(number) else None
    return out


def _tail(values) -> list:
    array = np.asarray(values, dtype=float).reshape(-1)
    return _safe(array[-MAX_POINTS:])


def _records(frame: pd.DataFrame, limit: int = 200) -> list:
    return _safe(frame.head(limit).reset_index(drop=True).to_dict(orient='records'))


#: 指标库前缀 → (选择器 section, 展示名)；顺序 = 左侧导航顺序 ✓
LAB_SECTIONS = (
    ('all', '全部指标'),
    ('tradingview', 'TradingView'),
    ('pta', 'PandasTa'),
    ('tqta', 'TqTa'),
    ('tqfunc', 'TqFunc'),
    ('ti', 'TuLip'),
    ('btind', 'BtInd'),
    ('talib', 'TA-Lib'),
    ('finta', 'FinTa'),
    ('pine', 'Pine'),
    ('alpha', 'Alpha'),
    ('kand', 'Kand'),
    ('wickra', 'Wickra'),
    ('vta', 'VectorTA'),
    ('ferro', 'FerroTA'),
    ('tulip', 'TulipRS'),
    ('pta_rs', 'PtaRS'),
    ('alpha101', 'Alpha101'),
    ('alpha191', 'Alpha191'),
)
_SECTION_LABEL = dict(LAB_SECTIONS[1:])
#: 交易系统只出信号、不是数值因子；Pair / Factors 是多合约库 → 不列 ✓
_EXCLUDED_FACTOR_PREFIXES = {'pair', 'factor', 'ts'}


def indicator_catalog(payload: dict) -> dict:
    """minibt 内置指标目录（给因子页的「更多指标和策略」选择器 ✓）

    只列**能算数值序列**的指标；交易系统 / 多合约库不列（因子评估是单标的
    时间序列，多合约用「面板因子图表」那套 ✓）。目录本身走
    ``indicator_catalog.catalog()`` 的磁盘缓存，不会每次反射整个库。
    """
    from ..desk import indicator_catalog as cat

    try:
        rows = cat.catalog(refresh=bool(payload.get('refresh')))
        error = ''
    except Exception as exc:                                     # noqa: BLE001
        rows = []
        error = f'{type(exc).__name__}: {exc}'
    items = []
    present = set()
    for entry in rows or []:
        prefix = str(entry.get('prefix') or '')
        if prefix in _EXCLUDED_FACTOR_PREFIXES:
            continue
        key = str(entry.get('key') or '')
        if not key:
            continue
        section = prefix if prefix in _SECTION_LABEL else 'all'
        present.add(section)
        items.append({
            'key': key,
            'label': str(entry.get('label') or key),
            'desc': str(entry.get('desc') or entry.get('name') or ''),
            'provider': str(entry.get('group') or ''),
            'section': section,
            'overlay': bool(entry.get('overlap', entry.get('overlay'))),
            'params': entry.get('params') or [],
        })
    sections = [{'key': 'all', 'label': '全部指标'}]
    sections += [{'key': key, 'label': label} for key, label in LAB_SECTIONS[1:]
                 if key in present]
    return {
        'groups': [{'key': 'builtin', 'label': '内置指标',
                    'sections': sections}],
        'items': items,
        'favorites': [],
        'total': len(items),
        'error': error,
    }


def local_data(payload: dict) -> dict:
    """本地图表可用的 CSV 列表（多合约选择器 / 商品搜索 ✓）"""
    from ..desk.local_data import LocalStore

    store = LocalStore()
    items = []
    for row in store.items():
        items.append({
            'key': str(row.get('key') or row.get('name') or ''),
            'name': str(row.get('name') or row.get('key') or ''),
            'path': str(row.get('path') or ''),
            'source': str(row.get('source') or ''),
            'symbol': str(row.get('symbol') or ''),
            'rows': int(row.get('rows') or 0),
            'size_text': str(row.get('size_text') or ''),
            'duration': row.get('duration'),
            # B3：品种主数据关联（未登记 → 空串）✓
            'instrument_id': str(row.get('instrument_id') or ''),
            'real_symbol': str(row.get('real_symbol') or ''),
            'instrument_name': str(row.get('instrument_name') or ''),
            'instrument_status': str(row.get('instrument_status') or ''),
            'instrument_renamed_from': str(
                row.get('instrument_renamed_from') or ''),
            'aliases': list(row.get('instrument_aliases') or []),
        })
    try:
        tdx = store.tdx_payload()
    except Exception:                                            # noqa: BLE001
        tdx = {'roots': [], 'counts': {}, 'periods': []}
    try:
        registry = store.instruments()
        instruments = registry.records()
        audit = registry.audit(local_names=[row['name'] for row in items])
    except Exception:                                            # noqa: BLE001
        instruments = []
        audit = {'ok': True, 'duplicates': [], 'broken_renames': [],
                 'rename_cycles': [], 'orphan_local_names': [],
                 'missing_local_names': [], 'counts': {}}
    return {'items': items, 'folders': list(store.folders), 'tdx': tdx,
            'instruments': instruments, 'instrument_audit': audit}


def local_tdx(payload: dict) -> dict:
    """通达信日线 / 5 分钟 / 1 分钟分页列表（本地图表同源 ✓）"""
    from ..desk.local_data import LocalStore

    store = LocalStore()
    return store.tdx_list(
        text=str(payload.get('text') or ''),
        period=str(payload.get('period') or 'day'),
        offset=int(payload.get('offset') or 0),
        limit=int(payload.get('limit') or 50),
    )


def job_start(payload: dict) -> dict:
    from .lab_jobs import get_manager
    resume_of = str(payload.get('resume_of') or '')
    if resume_of:
        job = get_manager().resume(resume_of)
        return {'id': job.id, 'name': job.name, 'status': job.status,
                'resumed_from': resume_of, 'memory_mb': job.memory_mb}
    name = str(payload.get('name') or '')
    if not name.startswith('lab'):
        raise ValueError('job_start 需要 lab_* 命令名')
    task_payload = payload.get('payload')
    if name == 'lab_downstream':
        task_payload = {'parts': task_payload or {}}
    elif not isinstance(task_payload, dict):
        raise ValueError('job_start 需要 payload 字典')
    memory_mb = payload.get('memory_mb')
    if memory_mb is not None:
        task_payload = dict(task_payload)
        task_payload['memory_mb'] = memory_mb
    job = get_manager().start(name, task_payload)
    return {'id': job.id, 'name': job.name, 'status': job.status,
            'memory_mb': job.memory_mb}


def job_status(payload: dict) -> dict:
    from .lab_jobs import get_manager
    return get_manager().status(str(payload.get('id') or ''))


def job_cancel(payload: dict) -> dict:
    from .lab_jobs import get_manager
    return get_manager().cancel(str(payload.get('id') or ''))


def job_queue(payload: dict) -> dict:
    """统一研究任务队列：列表 / 恢复 / 取消 / 清空 / 配置 ✓"""
    from .lab_jobs import get_manager

    manager = get_manager()
    action = str(payload.get('action') or 'list').strip().lower()
    if action in ('list', 'status', 'refresh'):
        return manager.list_jobs()
    if action == 'resume':
        job = manager.resume(str(payload.get('id') or ''))
        result = manager.list_jobs()
        result['job'] = manager.status(job.id)
        return result
    if action == 'cancel':
        cancelled = manager.cancel(str(payload.get('id') or ''))
        result = manager.list_jobs()
        result['cancelled'] = cancelled
        return result
    if action == 'clear':
        return manager.clear_finished()
    if action in ('configure', 'config', 'settings'):
        return manager.configure(
            max_concurrent=payload.get('max_concurrent'),
            memory_budget_mb=payload.get('memory_budget_mb'))
    raise ValueError(
        f'未知 action：{action!r}（list / resume / cancel / clear / configure）')


def contract_info(payload: dict) -> dict:
    """合约参数：优先读 CSV 里的 price_tick / volume_multiple ✓"""
    source = payload.get('data') or payload.get('path') or payload.get('name')
    if not source:
        raise ValueError('contract_info 需要 data')
    result = {
        'price_tick': 0.01, 'volume_multiple': 1.0,
        'margin_rate': 0.05, 'commission': 0.0,
    }
    try:
        frame = load_frame(source)
        for key in ('price_tick', 'volume_multiple', 'margin_rate',
                    'commission'):
            if key not in frame.columns:
                continue
            values = pd.to_numeric(frame[key], errors='coerce').dropna()
            if len(values):
                result[key] = float(values.iloc[0])
    except Exception:                                        # noqa: BLE001
        pass
    return result


def _frame_with_datetime(frame: pd.DataFrame) -> pd.DataFrame:
    """`load_frame` 把时间列设成了索引；指标计算入口要 ``datetime`` 列 ✓"""
    data = frame.copy()
    if 'datetime' in data.columns:
        return data
    if isinstance(data.index, pd.DatetimeIndex):
        data = data.reset_index()
        if 'index' in data.columns and 'datetime' not in data.columns:
            data = data.rename(columns={'index': 'datetime'})
        return data
    return data


def _indicator_result(frame: pd.DataFrame, key: str,
                      params: dict | None = None):
    """按目录 key 算指标原始结果（Series / DataFrame / None）"""
    from ..desk import indicator_catalog as cat

    result = cat.raw(_frame_with_datetime(frame), str(key), params or {})
    if result is None:
        raise ValueError(f'指标 {key} 计算失败（数据不足或参数不合法）')
    data = cat._pandas_of(result)                            # noqa: SLF001
    return result, data


def indicator_probe(payload: dict) -> dict:
    """先算一次指标：返回 ``series`` / ``frame`` + 可选 Line 列表 ✓"""
    from ..desk import indicator_catalog as cat

    key = str(payload.get('key') or '')
    if not key:
        raise ValueError('缺少指标 key')
    item = cat.entry(key)
    if item is None:
        raise ValueError(f'指标目录里没有 {key!r}')
    frame = load_frame(payload['data'])
    result, data = _indicator_result(frame, key, payload.get('params') or {})
    lines = []
    plotinfo = getattr(result, '_plotinfo', None)
    if isinstance(data, pd.Series):
        name = str(data.name or item.get('name') or key)
        lines = [{'name': name, 'label': name, 'color': ''}]
        kind = 'series'
    elif isinstance(data, pd.DataFrame):
        kind = 'frame'
        for column in data.columns:
            name = str(column)
            if not pd.api.types.is_numeric_dtype(data[column]):
                continue
            style = cat._line_style(plotinfo, name)          # noqa: SLF001
            color = style.get('line_color') or ''
            lines.append({'name': name, 'label': name,
                          'color': str(color or '')})
    else:
        raise ValueError(f'指标 {key} 返回了不支持的 {type(data).__name__}')
    return {
        'key': key,
        'label': str(item.get('label') or key),
        'kind': kind,
        'lines': lines,
        'params': cat.defaults(item),
        'param_meta': item.get('params') or [],
        'overlay': bool(item.get('overlap')),
    }


def _factor_series(frame: pd.DataFrame, spec: dict, cache: dict | None = None):
    """一个「指标 + 参数 + Line」选择 → 因子 Series（索引对齐 frame ✓）

    ``cache`` 用来复用**同一指标 + 同一组参数**的原始结果：例如 BOLL 选
    top/mid/bottom 三条线，只算一次 BOLL，再从同一个 IndFrame 取 3 列 ✓
    """
    from ..desk import indicator_catalog as cat

    key = str(spec.get('key') or spec.get('indicator') or '')
    if not key:
        raise ValueError('因子缺少指标 key')
    params = spec.get('params') or {}
    cache_key = (key, json.dumps(params, sort_keys=True, default=str))
    if cache is not None and cache_key in cache:
        result, data = cache[cache_key]
    else:
        result, data = _indicator_result(frame, key, params)
        if cache is not None:
            cache[cache_key] = (result, data)
    line = str(spec.get('line') or '')
    if isinstance(data, pd.Series):
        series = data.astype(float)
        line = line or str(series.name or '')
    elif isinstance(data, pd.DataFrame):
        if not line:
            numeric = [str(name) for name in data.columns
                       if pd.api.types.is_numeric_dtype(data[name])]
            if len(numeric) != 1:
                raise ValueError(f'指标 {key} 有多条线，请指定 line')
            line = numeric[0]
        if line not in data.columns:
            raise ValueError(f'指标 {key} 没有线 {line!r}：{list(data.columns)}')
        series = data[line].astype(float)
    else:
        raise ValueError(f'指标 {key} 不是序列 / 表格，不能做因子')
    series = series.replace([np.inf, -np.inf], np.nan)
    if len(series) == len(frame):
        series.index = frame.index
    elif len(series) < len(frame):
        series.index = frame.index[-len(series):]
    else:
        series = series.iloc[-len(frame):]
        series.index = frame.index
    item = cat.entry(key) or {}
    base = str(spec.get('label') or item.get('label') or key)
    params = spec.get('params') or {}
    if params:
        text = ','.join(f'{name}={value}' for name, value in params.items())
        if text and text not in base:
            base = f'{base}({text})'
    if line and str(line).lower() not in str(base).lower():
        base = f'{base}.{line}'
    return series.rename(base), item, line


def _unique_name(name: str, taken: set) -> str:
    text = str(name or 'factor')
    if text not in taken:
        taken.add(text)
        return text
    index = 2
    while f'{text}#{index}' in taken:
        index += 1
    text = f'{text}#{index}'
    taken.add(text)
    return text


def _factor_payload(report) -> dict:
    layered = {int(hz): _safe(series) for hz, series in report.layered.items()}
    return {
        'name': report.name,
        'summary': report.summary(),
        'ic': _safe(report.ic.reset_index().to_dict(orient='records')),
        'layered': layered,
        'monotonicity': _series_map(report.monotonicity),
        'turnover': _series_map(report.turnover),
        'meta': _safe(report.meta),
    }


def _evaluate_factors(frame: pd.DataFrame, specs: list[dict],
                      payload: dict) -> tuple[list[dict], pd.DataFrame | None]:
    """多因子 / 单因子共用：逐条评估 + 因子值矩阵（相关性用 ✓）"""
    from ..lab import evaluate_factor

    price = (series_of(payload['price'], frame=frame, label='price')
             if payload.get('price') else None)
    returns = None
    if price is None and payload.get('returns'):
        returns = series_of(payload.get('returns'), frame=frame,
                            label='returns')
    if price is None and returns is None:
        # 因子页没选价格（或下拉还没填）→ 默认用 close，别让评估直接失败 ✗
        if 'close' in frame.columns:
            price = frame['close'].astype(float)
        else:
            raise ValueError('price 和 returns 至少给一个（数据里也没有 close）')
    horizons = tuple(int(item) for item in
                     (payload.get('horizons') or (1, 2, 3, 5, 10)))
    columns: dict[str, pd.Series] = {}
    reports = []
    taken: set = set()
    cache: dict = {}
    for spec in specs:
        series, _item, _line = _factor_series(frame, spec, cache)
        name = _unique_name(str(spec.get('name') or series.name), taken)
        series = series.rename(name)
        report = evaluate_factor(
            series, price=price, returns=returns, name=name,
            horizons=horizons,
            n_groups=int(payload.get('n_groups') or 5),
            ic_window=int(payload.get('ic_window') or 60),
            method=str(payload.get('method') or 'spearman'),
            **{key: float(payload[key]) for key in
               ('min_abs_ic', 'min_icir', 'min_monotonic') if key in payload})
        reports.append(_factor_payload(report))
        columns[name] = series
    matrix = pd.concat(columns.values(), axis=1) if columns else None
    return reports, matrix


def _expression_series_on_frame(frame: pd.DataFrame, spec: dict) -> pd.Series:
    """单合约数据上的表达式因子（用于相关性去重）✓"""
    from ..lab import expr as lab_expr
    from ..lab.panel import Panel

    text = str(spec.get('expression') or spec.get('expr') or '')
    if not text:
        raise ValueError('表达式因子缺少 expression')
    panel = Panel.from_frames({'instrument': frame})
    wide = lab_expr.Expression(text).evaluate(panel)
    series = wide.iloc[:, 0].astype(float)
    return series.rename(str(spec.get('name') or text))


def _correlation_payload(frame: pd.DataFrame | None,
                         threshold: float = 0.8,
                         method: str = 'spearman') -> dict | None:
    if frame is None or frame.shape[1] < 2:
        return None
    from ..lab import factor_correlation

    matrix, pairs = factor_correlation(frame, threshold=threshold,
                                       method=method)
    return {
        'labels': [str(item) for item in matrix.columns],
        'matrix': _safe(matrix.to_numpy()),
        'pairs': _safe(pairs),
        'threshold': threshold,
    }


# ---------------------------------------------------------------------------
# 1) 因子
# ---------------------------------------------------------------------------
def factor_eval(payload: dict) -> dict:
    """因子评估（IC / 分层 / 衰减 / 换手 ✓）

    ``payload['factors']`` 可以给多个「指标 + Line」：每个都独立评估；
    1 个 → 兼容旧版的单因子返回；多个 → ``{'factors': [...], 'correlation': ...}``。
    旧的 ``payload['factor']``（列名）仍然保留 ✓
    """
    frame = load_frame(payload['data'])
    specs = payload.get('factors') or []
    if specs:
        reports, matrix = _evaluate_factors(frame, specs, payload)
        if len(reports) == 1:
            return reports[0]
        return {
            'factors': reports,
            'correlation': _correlation_payload(
                matrix, threshold=float(payload.get('threshold') or 0.8),
                method=str(payload.get('method') or 'spearman')),
            'kind': 'multi',
        }

    from ..lab import evaluate_factor

    factor = series_of(payload['factor'], frame=frame, label='factor')
    price = (series_of(payload['price'], frame=frame, label='price')
             if payload.get('price') else None)
    returns = None
    if price is None and payload.get('returns'):
        returns = series_of(payload.get('returns'), frame=frame, label='returns')
    if price is None and returns is None:
        # 没选价格列 / 未来收益列 → 默认 close（和因子页一致 ✓）
        if 'close' in frame.columns:
            price = frame['close'].astype(float)
        else:
            raise ValueError('price 和 returns 至少给一个（数据里也没有 close）')
    horizons = tuple(int(item) for item in
                     (payload.get('horizons') or (1, 2, 3, 5, 10)))
    report = evaluate_factor(
        factor, price=price, returns=returns,
        name=str(payload.get('name') or factor.name or 'factor'),
        horizons=horizons,
        n_groups=int(payload.get('n_groups') or 5),
        ic_window=int(payload.get('ic_window') or 60),
        method=str(payload.get('method') or 'spearman'),
        **{key: float(payload[key]) for key in
           ('min_abs_ic', 'min_icir', 'min_monotonic') if key in payload})
    return _factor_payload(report)


def factor_corr(payload: dict) -> dict:
    """因子相关性矩阵 + 高相关因子对 ✓

    ``payload['factors']`` = 因子页选中的指标 / Line（优先）；
    没有就给 ``columns`` 做普通列相关 ✓
    """
    from ..lab import factor_correlation

    frame = load_frame(payload['data'])
    specs = payload.get('factors')
    matrix_frame = None
    if specs:
        columns: dict[str, pd.Series] = {}
        taken: set = set()
        cache: dict = {}
        # ★ 相关性去重 = 用户选的价格列 + 因子列（不是原始 KLine 列）
        price = payload.get('price')
        if price:
            price_name = str(payload.get('price_name') or (
                price if isinstance(price, str) else 'price'))
            price_series = series_of(price, frame=frame, label=price_name)
            columns[price_name] = price_series.rename(price_name)
            taken.add(price_name)
        for spec in specs:
            if str(spec.get('kind') or '') == 'expression':
                series = _expression_series_on_frame(frame, spec)
                name = _unique_name(str(spec.get('name') or series.name), taken)
                columns[name] = series.rename(name)
                continue
            series, _item, _line = _factor_series(frame, spec, cache)
            name = _unique_name(str(spec.get('name') or series.name), taken)
            columns[name] = series.rename(name)
        matrix_frame = pd.concat(columns.values(), axis=1)
    columns = payload.get('columns') or payload.get('factors')
    if matrix_frame is not None:
        frame = matrix_frame
    elif columns:
        missing = [item for item in columns if item not in frame.columns]
        if missing:
            raise ValueError(f'列不存在：{missing}')
        frame = frame[list(columns)]
    else:
        frame = frame.select_dtypes(include='number')
    matrix, pairs = factor_correlation(
        frame, threshold=float(payload.get('threshold') or 0.8),
        method=str(payload.get('method') or 'spearman'))
    return {
        'labels': [str(item) for item in matrix.columns],
        'matrix': _safe(matrix.to_numpy()),
        'pairs': _safe(pairs),
        'threshold': float(payload.get('threshold') or 0.8),
    }


def columns(payload: dict) -> dict:
    """数据源 → 列信息（前端下拉用：列名 / 数值列 / 行数 / 起止 ✓）"""
    frame = load_frame(payload['data'])
    numeric = [str(name) for name in frame.columns
               if pd.api.types.is_numeric_dtype(frame[name])]
    start = end = None
    if len(frame) and isinstance(frame.index, pd.DatetimeIndex):
        start = str(frame.index[0])
        end = str(frame.index[-1])
    return {
        'columns': [str(name) for name in frame.columns],
        'numeric': numeric,
        'rows': int(len(frame)),
        'start': start,
        'end': end,
        'index': 'datetime' if isinstance(frame.index, pd.DatetimeIndex) else 'range',
    }


# ---------------------------------------------------------------------------
# 2) 过拟合
# ---------------------------------------------------------------------------
def _risk_level(dsr: dict, pbo: dict | None) -> str:
    """风险徽标：低 / 中 / 高（给前端一个词，判定逻辑留在后端 ✓）"""
    try:
        value = float(dsr.get('dsr'))
    except (TypeError, ValueError):
        return '未知'
    if not math.isfinite(value):
        return '未知'
    try:
        pbo_value = float((pbo or {}).get('pbo'))
    except (TypeError, ValueError):
        pbo_value = None
    if value >= 0.95 and (pbo_value is None or pbo_value <= 0.10):
        return '低'
    if value >= 0.90 and (pbo_value is None or pbo_value <= 0.30):
        return '中'
    return '高'


def overfit(payload: dict) -> dict:
    """DSR / PBO 过拟合检验 ✓"""
    from ..lab import deflated_sharpe_ratio, pbo_cscv

    frame = None
    if isinstance(payload.get('data'), (dict, str)):
        frame = load_frame(payload['data'])
    returns = series_of(payload['returns'], frame=frame, label='returns')

    trials = None
    if payload.get('trial_sharpes') is not None:
        trials = series_of(payload['trial_sharpes'], frame=frame,
                           label='trial_sharpes')
    dsr = deflated_sharpe_ratio(
        returns, trial_sharpes=trials,
        var_sr=payload.get('var_sr'), n_trials=payload.get('n_trials'),
        periods=int(payload.get('periods') or 252))

    pbo = None
    if payload.get('perf') is not None:
        matrix = load_frame(payload['perf'])
        columns = payload.get('perf_columns')
        if columns:
            matrix = matrix[[item for item in columns if item in matrix.columns]]
        matrix = matrix.select_dtypes(include='number')
        if matrix.shape[1] < 2:
            raise ValueError('PBO 需要至少 2 列收益率（T×N 矩阵）')
        pbo = pbo_cscv(matrix, n_splits=int(payload.get('n_splits') or 10))
        pbo = dict(pbo)
        pbo['logits'] = pbo.get('logits', [])[:MAX_LOGITS]

    ci = None
    if payload.get('bootstrap'):
        from ..lab import bootstrap_ci

        options = payload['bootstrap'] if isinstance(
            payload['bootstrap'], dict) else {}
        ci = bootstrap_ci(
            returns,
            n_boot=int(options.get('n_boot') or 1000),
            seed=int(options.get('seed') or 0),
            block_size=options.get('block_size'),
            periods=int(payload.get('periods') or 252))

    return {
        'dsr': _safe(dsr),
        'pbo': _safe(pbo),
        'ci': _safe(ci),
        'risk': _risk_level(_safe(dsr) or {}, _safe(pbo)),
        'n_obs': int(returns.dropna().size),
    }


# ---------------------------------------------------------------------------
# 3) 参数扫描
# ---------------------------------------------------------------------------
def scan_plateau(payload: dict) -> dict:
    """参数扫描 → 平原 / 尖峰 ✓"""
    from ..lab import ScanTable

    frame = load_frame(payload['scan'])
    table = ScanTable(
        frame,
        param_cols=payload.get('param_cols'),
        objective=payload.get('objective'),
        maximize=bool(payload.get('maximize', True)))
    top_k = int(payload.get('top_k') or 5)
    plateau = table.plateau(
        distance=int(payload.get('distance') or 1),
        top_k=top_k,
        plateau_ratio=float(payload.get('plateau_ratio') or 0.5),
        spike_ratio=float(payload.get('spike_ratio') or 0.3))
    best = table.best()
    cell_index = payload.get('row', payload.get('cell', payload.get('index')))
    cell_params = (payload.get('params')
                   if isinstance(payload.get('params'), dict) else None)
    cell_payload = None
    if cell_index is not None or cell_params is not None:
        cell_payload = table.expand(
            index=cell_index, params=cell_params,
            distance=int(payload.get('distance') or 1))
    return {
        'plateau': _safe(plateau),
        'objective': table.objective,
        'param_cols': list(table.param_cols),
        'maximize': bool(table.maximize),
        'best': _safe(best.to_dict()),
        'top': _records(table.top(top_k)),
        # 整张表（最多 500 行）给前端画**热力图**：5×5 / 10×10 网格够用 ✓
        'rows': _records(frame, limit=500),
        'grid': _safe(table.grid()),
        'cell': _safe(cell_payload),
        'n_rows': int(len(frame)),
    }


# ---------------------------------------------------------------------------
# 4) Walk-forward
# ---------------------------------------------------------------------------
def _strategy_runner(file: str, frame: pd.DataFrame, params=None,
                     name: str = 'data', frames=None) -> pd.Series:
    """默认 runner：策略文件 + 数据 → 收益序列（支持多合约 frames ✓）"""
    from . import research

    sources = dict(frames or {})
    sources.setdefault(name, frame)
    output = research.run_strategy_slice(
        file, sources, params=params or {}, with_returns=True)
    strategies = output.get('strategies') or []
    if not strategies or not strategies[0].get('returns'):
        raise ValueError('策略没有产出收益序列（检查策略是否真的开平仓）')
    values = np.asarray(strategies[0]['returns'], dtype=float)
    index = frame.index[-len(values):]
    return pd.Series(values, index=index, name='returns')


def walkforward(payload: dict, runner=None) -> dict:
    """walk-forward（两种模式 ✓）

    * ``returns`` 模式：对**已有收益序列**做窗口切分与样本外统计；
    * ``strategy`` 模式：给策略文件 + 数据，每个窗口内跑一次回测
      （``runner`` 可注入，默认走 :func:`_strategy_runner`）。
    """
    from ..lab import walk_forward

    train = int(payload.get('train') or 0)
    test = int(payload.get('test') or 0)
    if train < 1 or test < 1:
        raise ValueError('walk-forward 需要正整数 train / test')
    step = payload.get('step')
    mode = str(payload.get('mode') or
               ('strategy' if payload.get('file') else 'returns'))
    periods = int(payload.get('periods') or 0)
    total_windows = 0
    try:
        from .lab_jobs import emit_progress
    except Exception:                                        # noqa: BLE001
        def emit_progress(*_args, **_kwargs):
            return None

    if mode == 'returns':
        frame = load_frame(payload['data']) if isinstance(
            payload.get('data'), (dict, str)) else None
        returns = series_of(payload.get('returns') or payload.get('data'),
                            frame=frame, label='returns')
        data = pd.DataFrame({'returns': returns.astype(float)})
        from ..lab.walkforward import make_windows
        total_windows = len(make_windows(len(data), train, test, step,
                                         str(payload.get('mode_window')
                                             or 'rolling')))

        def run(train_part, test_part, _window):
            return test_part['returns']
    elif mode == 'strategy':
        file = str(payload.get('file') or '')
        if not file:
            raise ValueError('strategy 模式需要 file（策略 .py 路径）')
        sources = payload.get('data')
        if not isinstance(sources, dict):
            raise ValueError('strategy 模式需要 data：{数据名: 数据源}')
        frames = {str(key): load_frame(value) for key, value in sources.items()}
        data_name = str(payload.get('data_name') or next(iter(frames)))
        if data_name not in frames:
            raise ValueError(f'data_name={data_name!r} 不在 data 里：{list(frames)}')
        # 窗口按「主数据」切（多合约策略在 M5 里再按索引对齐 ✓）
        data = frames[data_name]
        from ..lab.walkforward import make_windows
        total_windows = len(make_windows(len(data), train, test, step,
                                         str(payload.get('mode_window')
                                             or 'rolling')))
        runner = runner or _strategy_runner

        optimize_params = payload.get('optimize_params') or {}

        def _expanded(values):
            if isinstance(values, (list, tuple)) and len(values) >= 2:
                nums = [float(item) for item in values]
                if len(nums) == 2:
                    nums = [nums[0], nums[1], 1.0]
                low, high = min(nums[0], nums[-1]), max(nums[0], nums[-1])
                step = abs(nums[1] - nums[0]) or max(1.0, high - low)
                out, current = [], low
                while current <= high + 1e-9 and len(out) < 30:
                    out.append(int(current) if float(current).is_integer()
                               else round(current, 8))
                    current += step
                return out or [values]
            return [values]

        def _combinations():
            if not isinstance(optimize_params, dict) or not optimize_params:
                return []
            from itertools import product
            keys = list(optimize_params)
            return [dict(zip(keys, combo)) for combo in product(
                *(_expanded(optimize_params[key]) for key in keys))][:12]

        def run(train_part, test_part, _window):
            emit_progress((_window.index + 1) / max(1, total_windows) * 100,
                          f'WF 窗口 {_window.index + 1}/{total_windows}')
            joined = pd.concat([train_part, test_part])
            # 多合约：其它腿按主数据的窗口首尾截取，保持同一段样本 ✓
            start, end = joined.index[0], joined.index[-1]
            window_frames = {}
            for key, source in frames.items():
                try:
                    part = source.loc[start:end]
                except Exception:                                # noqa: BLE001
                    part = joined
                window_frames[key] = part
            window_frames[data_name] = joined
            combos = _combinations()
            best_params = payload.get('params') or {}
            if combos:
                best_score = -float('inf')
                t0, t1 = train_part.index[0], train_part.index[-1]
                train_frames = {}
                for key, source in frames.items():
                    try:
                        train_frames[key] = source.loc[t0:t1]
                    except Exception:                            # noqa: BLE001
                        train_frames[key] = train_part
                train_frames[data_name] = train_part
                for combo in combos:
                    try:
                        try:
                            train_values = runner(
                                file, train_part, combo, data_name,
                                frames=train_frames)
                        except TypeError:
                            train_values = runner(
                                file, train_part, combo, data_name)
                        train_series = pd.Series(
                            np.asarray(train_values, dtype=float)).dropna()
                        if len(train_series) < 3 or not train_series.std():
                            continue
                        score = float(train_series.mean()
                                      / train_series.std(ddof=1))
                        if score > best_score:
                            best_score = score
                            best_params = combo
                    except Exception:                            # noqa: BLE001
                        continue
            try:
                values = runner(file, joined, best_params,
                                data_name, frames=window_frames)
            except TypeError:
                values = runner(file, joined, best_params, data_name)
            values = pd.Series(np.asarray(values, dtype=float))
            test_values = values.iloc[-len(test_part):].set_axis(test_part.index)
            if combos:
                return {'returns': test_values, 'params': best_params}
            return test_values
    else:
        raise ValueError(f'未知 mode：{mode!r}（只能是 returns / strategy）')

    if not periods:
        periods = infer_periods(data.index)
    result = walk_forward(data, run, train=train, test=test, step=step,
                          mode=str(payload.get('mode_window') or 'rolling'),
                          periods=periods)
    summary = result.summary()
    stability = result.param_stability()
    return {
        'mode': mode,
        'summary': _safe(summary),
        'windows': _safe(result.windows),
        'stability': _records(stability.reset_index().rename(
            columns={'index': 'param'})) if not stability.empty else [],
        'oos': _tail(result.oos_returns.to_numpy()),
        'oos_index': [str(item) for item in result.oos_returns.index][-MAX_POINTS:],
    }


# ---------------------------------------------------------------------------
# 5) 门槛 / 流水线 / 台账
# ---------------------------------------------------------------------------
def _rule_list(items) -> list:
    from ..lab.gates import Rule

    rules = []
    for item in items or []:
        if isinstance(item, Rule):
            rules.append(item)
        elif isinstance(item, dict):
            rules.append(Rule(metric=str(item['metric']), op=str(item['op']),
                              value=float(item['value']),
                              note=str(item.get('note') or ''),
                              optional=bool(item.get('optional', False))))
    return rules


def gate_check(payload: dict) -> dict:
    """阶段门槛检查（可选写入 pipeline.json ✓）"""
    from ..lab import check_stage
    from ..lab.gates import Pipeline

    stage = str(payload.get('stage') or '')
    if not stage:
        raise ValueError('gate 需要 stage')
    metrics = payload.get('metrics') or {}
    if not isinstance(metrics, dict):
        raise ValueError('metrics 必须是 {指标名: 数值}')
    rules = _rule_list(payload.get('rules'))
    if payload.get('root'):
        report = Pipeline(str(payload['root'])).check(
            stage, metrics, run_id=payload.get('run_id'),
            rules=rules or None)
    else:
        report = check_stage(stage, metrics, rules=rules or None)
    return {
        'summary': _safe(report.summary()),
        'rules': _safe(report.results),
        'frame': _records(report.to_frame()),
    }


def pipeline_status(payload: dict) -> dict:
    """流水线状态：``status`` / ``check`` / ``reset`` ✓"""
    from ..lab.gates import Pipeline

    root = str(payload.get('root') or default_root())
    pipeline = Pipeline(root)
    action = str(payload.get('action') or 'status')
    if action == 'check':
        report = pipeline.check(str(payload.get('stage') or ''),
                                payload.get('metrics') or {},
                                run_id=payload.get('run_id'),
                                rules=_rule_list(payload.get('rules')) or None)
        result = {'summary': _safe(report.summary()),
                  'rules': _safe(report.results)}
    elif action == 'reset':
        pipeline.reset(payload.get('stage'))
        result = {}
    elif action == 'status':
        result = {}
    else:
        raise ValueError(f'未知 action：{action!r}（status / check / reset）')

    status = pipeline.status()
    advanced = {}
    for stage in ('backtest', 'robustness', 'papertrade', 'live'):
        ok, reasons = pipeline.can_advance(stage)
        advanced[stage] = {'ok': bool(ok), 'reasons': reasons}
    return {
        'root': root,
        'action': action,
        'status': _records(status),
        'can_advance': _safe(advanced),
        **result,
    }


def ledger(payload: dict) -> dict:
    """实验台账：``list`` / ``add`` / ``compare`` / ``manifest`` ✓"""
    from ..lab.ledger import Ledger, RunRecord

    root = str(payload.get('root') or default_root())
    store = Ledger(root)
    action = str(payload.get('action') or 'list')
    if action == 'list':
        items = store.filter(stage=payload.get('stage'),
                             strategy=payload.get('strategy'),
                             tag=payload.get('tag'))
        return {'root': root, 'action': action,
                'records': _safe([item.to_dict() for item in items]),
                'frame': _records(store.to_frame()) if items else []}
    if action == 'add':
        record_payload = payload.get('record')
        if not isinstance(record_payload, dict):
            raise ValueError('add 需要 record 字典')
        record = (RunRecord.from_dict(record_payload)
                  if record_payload.get('run_id')
                  else RunRecord.create(**record_payload))
        store.add(record)
        return {'root': root, 'action': action,
                'record': _safe(record.to_dict())}
    if action == 'compare':
        ids = payload.get('run_ids') or []
        table = store.compare(ids)
        return {'root': root, 'action': action,
                'frame': _records(table, limit=50)}
    if action == 'manifest':
        return {'root': root, 'action': action, 'manifest': _safe(
            store.manifest())}
    raise ValueError(f'未知 action：{action!r}（list / add / compare / manifest）')


# ---------------------------------------------------------------------------
# 7) 因子图表（pylightcharts；desk iframe）
# ---------------------------------------------------------------------------
#: 图表渲染版本（主题 / 样式改动后让旧缓存失效 ✓）
CHART_STYLE_VERSION = '2'

#: 图表 key → 标题（顺序也决定前端展示顺序 ✓）
CHART_TITLES = {
    'group_cum': '分组累计收益',
    'distribution': '多空 / 多空均值分布',
    'ic': 'IC 时间序列',
    'monthly_ic': '月度 IC',
    'ic_hist': 'IC 分布',
    'qq': 'IC 正态 Q-Q',
    'autocorr': '因子自相关',
}


def _charts_root() -> Path:
    """图表缓存目录（`MINIBT_LAB_CHARTS_DIR` 可覆盖，测试用 ✓）"""
    import tempfile

    override = os.environ.get('MINIBT_LAB_CHARTS_DIR')
    if override:
        return Path(override)
    return Path(tempfile.gettempdir()) / 'minibt_lab_charts'


def _portfolio_root() -> Path:
    """组合回测缓存目录（`MINIBT_LAB_PORTFOLIO_DIR` 可覆盖 ✓）"""
    import tempfile

    override = os.environ.get('MINIBT_LAB_PORTFOLIO_DIR')
    if override:
        return Path(override)
    return Path(tempfile.gettempdir()) / 'minibt_lab_portfolio'


def infer_periods(index) -> int:
    """按数据周期推断年化期数（日 / 60 分 / 1 分）✓"""
    try:
        values = pd.DatetimeIndex(pd.to_datetime(index)).to_series()
        diffs = values.diff().dt.total_seconds().dropna()
        diffs = diffs[diffs > 0]
        if diffs.empty:
            return 252
        seconds = float(diffs.median())
        if seconds <= 90:
            return 252 * 240
        if seconds <= 360:
            return 252 * 48
        if seconds <= 1200:
            return 252 * 16
        if seconds <= 4000:
            return 252 * 4
    except Exception:                                        # noqa: BLE001
        pass
    return 252


def _load_panel(source) -> 'object':
    """数据源 → ``Panel``（多合约 / 长表 / 单文件都认 ✓）"""
    from ..lab import Panel

    if isinstance(source, dict):
        for key in ('paths', 'names', 'instruments'):
            if isinstance(source.get(key), dict):
                return Panel.from_local(source[key])
        for key in ('rows', 'records'):
            if isinstance(source.get(key), list):
                return Panel.from_long(pd.DataFrame(source[key]))
        if source.get('path'):
            name = str(source.get('name') or 'instrument')
            return Panel.from_frames({name: load_frame(source['path'])})
    if isinstance(source, str):
        text = source
        if os.path.isfile(text):
            try:
                mapping = _json_mapping(text)
            except (ValueError, OSError):
                mapping = None
            if mapping:
                return Panel.from_local(mapping)
            return Panel.from_frames({Path(text).stem: load_frame(text)})
        # LocalDatas 名 → 用 LocalDatas 取路径（多合约要显式给 dict ✓）
        path = _local_path(text)
        if not path:
            raise FileNotFoundError(f'找不到数据：{text}')
        return Panel.from_frames({text: load_frame(path)})
    raise ValueError('data 需要 {"paths": {...}} / {"path": ...} / 长表')


def _json_mapping(path: str) -> dict | None:
    """``{"pp2701": "DCE_pp2701_60", ...}`` 这种 JSON / 或者多合约数据 ✓"""
    text = Path(path).read_text(encoding='utf-8', errors='ignore').strip()
    if not text.startswith('{'):
        return None
    data = json.loads(text)
    return data if isinstance(data, dict) else None


def _panel_indicator_factor(panel, spec: dict) -> pd.DataFrame:
    """多合约面板 → 每个合约各算一次指标 → 因子宽表 ✓"""
    dates = panel.fields['close'].index
    instruments = list(panel.fields['close'].columns)
    out: dict[str, pd.Series] = {}
    for instrument in instruments:
        columns = {name: field[instrument]
                   for name, field in panel.fields.items()}
        frame = pd.DataFrame(columns, index=dates)
        frame.index.name = 'datetime'
        series, _item, _line = _factor_series(frame, spec)
        out[str(instrument)] = series.reindex(dates)
    return pd.DataFrame(out, index=dates)


def _horizon_values(payload: dict) -> list[int]:
    values = payload.get('horizons')
    if values is None:
        values = [payload.get('horizon') or 1]
    if isinstance(values, str):
        values = values.replace('，', ',').split(',')
    out: list[int] = []
    for item in values:
        try:
            value = int(float(item))
        except (TypeError, ValueError):
            continue
        if value > 0 and value not in out:
            out.append(value)
    return out or [1]


def _price_label(panel, price, horizon: int) -> pd.DataFrame | None:
    """用户选的价格列 → 未来收益宽表（没选/字段不存在 → close）✓"""
    field = str(price or 'close')
    if field not in panel.fields:
        field = 'close'
    if field not in panel.fields:
        return None
    wide = panel[field]
    return wide.shift(-int(horizon)) / wide - 1.0


def _analysis_factor(panel, spec: dict):
    """因子选择 → (宽表, 名称, cache key)；表达式 / 指标都支持 ✓"""
    from ..lab import expr as lab_expr

    kind = str(spec.get('kind') or '')
    expression = str(spec.get('expression') or spec.get('expr') or '')
    if kind == 'expression' or (expression and not spec.get('key')):
        if not expression:
            raise ValueError('表达式因子缺少 expression')
        name = str(spec.get('name') or expression)
        return lab_expr.Expression(expression).evaluate(panel), name, f'expr:{name}'
    wide = _panel_indicator_factor(panel, spec)
    from ..desk import indicator_catalog as cat
    key = str(spec.get('key') or '')
    item = cat.entry(key) or {}
    base = str(spec.get('label') or item.get('label') or key)
    params = spec.get('params') or {}
    if params:
        text = ','.join(f'{name}={value}' for name, value in params.items())
        if text and text not in base:
            base = f'{base}({text})'
    line = str(spec.get('line') or '')
    if line and line.lower() not in base.lower():
        base = f'{base}.{line}'
    return wide, base, 'indicator:' + json.dumps(spec, sort_keys=True, default=str)


def factor_combine(payload: dict) -> dict:
    """多因子合成：IC / ICIR / 等权 → 合成分数 ✓"""
    from ..lab import expr as lab_expr
    from ..lab.allocation import combine_signals
    from ..lab.panel_factor import evaluate_panel_factor

    source = payload.get('data')
    if not source:
        raise ValueError('factor_combine 需要 data')
    panel = _load_panel(source)
    specs = payload.get('factors') or []
    if len(specs) < 2:
        raise ValueError('多因子合成至少需要 2 个因子')
    try:
        lab_expr.register_catalog(only=(
            'rsi', 'sma', 'ema', 'atr', 'macd', 'bbands', 'cci', 'adx',
            'obv', 'mfi', 'roc', 'stoch', 'willr'))
    except Exception:                                        # noqa: BLE001
        pass
    horizon = max(1, int(payload.get('horizon') or 1))
    method = str(payload.get('method') or 'icir')
    train_ratio = min(0.9, max(0.2, float(payload.get('train_ratio') or 0.6)))
    label = panel.returns(horizon)
    frames = {}
    factor_ics = {}
    split = max(20, int(len(panel.dates) * train_ratio))
    for spec in specs:
        wide, name, key = _analysis_factor(panel, spec)
        if wide is None or wide.empty:
            continue
        wide = wide.reindex(index=panel.dates, columns=panel.instruments)
        frames[name] = wide
        train = wide.iloc[:split]
        target = label.iloc[:split]
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            ic = train.corrwith(
                target, axis=1, method='spearman').dropna()
        factor_ics[name] = {
            'ic_mean': float(ic.mean()) if len(ic) else 0.0,
            'ic_std': float(ic.std(ddof=1)) if len(ic) > 1 else 0.0,
            'icir': (float(ic.mean() / ic.std(ddof=1))
                    if len(ic) > 1 and ic.std(ddof=1) else 0.0),
        }
    if len(frames) < 2:
        raise ValueError('有效因子少于 2 个')
    if payload.get('orthogonalize'):
        names = list(frames)
        base = frames[names[0]]
        for name in names[1:]:
            corr = frames[name].corrwith(base, axis=1)
            frames[name] = frames[name].sub(base.mul(corr, axis=0))
        factor_ics = {}
        for name, frame in frames.items():
            train = frame.iloc[:split]
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                ic = train.corrwith(label.iloc[:split], axis=1,
                                    method='spearman').dropna()
            factor_ics[name] = {
                'ic_mean': float(ic.mean()) if len(ic) else 0.0,
                'ic_std': float(ic.std(ddof=1)) if len(ic) > 1 else 0.0,
                'icir': (float(ic.mean() / ic.std(ddof=1))
                        if len(ic) > 1 and ic.std(ddof=1) else 0.0),
            }
    model_info = {}
    if method in ('model', 'gbdt', 'ml', 'ridge', 'linear'):
        features = {name: frame.rank(axis=1, pct=True).fillna(0.5)
                    for name, frame in frames.items()}
        long = pd.concat({
            name: frame.stack(dropna=False)
            for name, frame in features.items()}, axis=1)
        target_long = label.stack(dropna=False).rename('y')
        data = long.join(target_long, how='inner').dropna()
        dates = data.index.get_level_values(0)
        train_data = data[dates.isin(panel.dates[:split])]
        if len(train_data) < 20:
            raise ValueError('模型训练样本不足')
        if method in ('ridge', 'linear'):
            from sklearn.linear_model import Ridge
            model = Ridge(alpha=float(payload.get('ridge_alpha') or 1.0))
        else:
            from ..lab.models import SklearnModel
            model = SklearnModel('hist_gradient_boosting', max_iter=100)
        model.fit(train_data[list(features)], train_data['y'])
        prediction = model.predict(data[list(features)])
        combined = pd.Series(prediction, index=data.index).unstack()
        combined = combined.reindex(index=panel.dates,
                                    columns=panel.instruments)
        raw = {}
        model_info = {
            'kind': ('ridge' if method in ('ridge', 'linear')
                     else 'hist_gradient_boosting'),
            'n_train': int(len(train_data)),
            'n_features': len(features),
        }
    else:
        if method == 'equal':
            raw = {name: 1.0 for name in frames}
        elif method == 'ic':
            raw = {name: info['ic_mean'] for name, info in factor_ics.items()}
        else:  # icir
            raw = {name: info['icir'] for name, info in factor_ics.items()}
        total = sum(raw.values())
        if abs(total) < 1e-12:
            raw = {name: 1.0 for name in frames}
            total = float(len(frames))
        magnitude = {name: abs(value) / abs(total)
                     for name, value in raw.items()}
        combined = combine_signals(frames, magnitude, method='csrank')
        if total < 0:
            combined = -combined
    # IC 衰减 / 半衰期 / 因子拥挤度（训练段内）✓
    decay = []
    import warnings
    for lag in range(0, 6):
        shifted = combined.shift(lag).iloc[:split]
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            ic = shifted.corrwith(label.iloc[:split], axis=1,
                                  method='spearman').dropna()
        decay.append({'lag': lag,
                      'ic': float(ic.mean()) if len(ic) else 0.0})
    base_abs = abs(decay[0]['ic']) if decay else 0.0
    half_life = None
    for item in decay[1:]:
        if base_abs and abs(item['ic']) <= base_abs / 2:
            half_life = item['lag']
            break
    pair_corrs = []
    names = list(frames)
    for left in range(len(names)):
        for right in range(left + 1, len(names)):
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                values = frames[names[left]].corrwith(
                    frames[names[right]], axis=1).abs().dropna()
            if len(values):
                pair_corrs.append(float(values.mean()))
    crowding = float(sum(pair_corrs) / len(pair_corrs)) if pair_corrs else 0.0
    full_report = evaluate_panel_factor(
        combined, label=label, panel=panel, horizon=horizon,
        n_groups=int(payload.get('n_groups') or 5))
    oos_report = evaluate_panel_factor(
        combined.iloc[split:], label=label.iloc[split:], panel=panel,
        horizon=horizon, n_groups=int(payload.get('n_groups') or 5))
    key = hashlib.sha1(json.dumps({
        'data': source, 'factors': specs, 'horizon': horizon,
        'method': method, 'train_ratio': train_ratio,
    }, sort_keys=True, default=str).encode('utf-8')).hexdigest()[:12]
    folder = Path(default_root()) / 'factor_synthesis' / key
    folder.mkdir(parents=True, exist_ok=True)
    signal_file = folder / 'signal.csv'
    combined.to_csv(signal_file, encoding='utf-8-sig')
    return {
        'key': key,
        'method': method,
        'horizon': horizon,
        'train_ratio': train_ratio,
        'split_index': split,
        'weights': _safe(raw),
        'model': _safe(model_info),
        'factor_ics': _safe(factor_ics),
        'summary': _safe(_panel_summary(full_report)),
        'oos_summary': _safe(_panel_summary(oos_report)),
        'signal_file': str(signal_file),
        'decay': _safe(decay),
        'half_life': half_life,
        'crowding': crowding,
        'n_factors': len(frames),
        'instruments': list(panel.instruments),
    }


def _panel_summary(report) -> dict:
    summary = dict(getattr(report, 'summary', {}) or {})
    horizon = int((getattr(report, 'meta', {}) or {}).get('horizon') or 1)
    summary['primary_horizon'] = horizon
    summary.setdefault('primary_ic', summary.get('ic_mean'))
    summary.setdefault('primary_icir', summary.get('icir'))
    ic = summary.get('ic_mean')
    icir = summary.get('icir')
    try:
        summary.setdefault('passed', bool(
            abs(float(ic)) >= 0.03 and abs(float(icir)) >= 0.3))
    except (TypeError, ValueError):
        summary.setdefault('passed', False)
    return _safe(summary)


def _flag_value(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ('1', 'true', 'yes', 'on'):
            return True
        if text in ('0', 'false', 'no', 'off', ''):
            return False
    return bool(value)


def _signal_ratios(payload: dict) -> tuple[float, float, float]:
    value = payload.get('ratios')
    if value is None:
        train = payload.get('train_ratio')
        if train is None:
            return (0.6, 0.2, 0.2)
        train = float(train)
        valid = payload.get('valid_ratio')
        test = payload.get('test_ratio')
        if valid is None and test is None:
            rest = max(0.0, 1.0 - train)
            return (train, rest / 2.0, rest / 2.0)
        valid = float(valid or 0.0)
        test = (float(test) if test is not None
                else max(0.0, 1.0 - train - valid))
        return (train, valid, test)
    if isinstance(value, str):
        parts = [item for item in value.replace('，', ',').split(',')
                 if item.strip()]
        values = [float(item) for item in parts]
    elif isinstance(value, (list, tuple)):
        values = [float(item) for item in value]
    else:
        raise ValueError('ratios 需要 3 个比例')
    if len(values) != 3:
        raise ValueError('ratios 需要 3 个比例（train / valid / test）')
    return (values[0], values[1], values[2])


def _signal_needs_catalog(payload: dict) -> bool:
    """只有表达式真的用到指标名时才注册目录（避免全局注册副作用 ✓）"""
    names = ('rsi', 'sma', 'ema', 'atr', 'macd', 'bbands', 'cci', 'adx',
             'obv', 'mfi', 'roc', 'stoch', 'willr')

    def check(text: str) -> bool:
        if not text:
            return False
        if ':' in text:
            return True
        return any(re.search(rf'\b{name}\s*\(', text, re.I)
                   for name in names)

    specs = payload.get('factors')
    if isinstance(specs, list) and specs:
        for item in specs:
            if isinstance(item, str) and check(item):
                return True
            if isinstance(item, dict) and str(
                    item.get('kind') or 'expression') == 'expression':
                if check(str(item.get('expression') or item.get('expr')
                          or '')):
                    return True
        return False
    return check(str(payload.get('expression') or payload.get('formula')
                     or ''))


def signal_study(payload: dict) -> dict:
    """Signal 因子研究工作台：公式 / 多因子 → 切分 IC / 分位 / 多空 ✓"""
    from ..lab import expr as lab_expr
    from ..lab.ledger import Ledger
    from ..lab.signal import (combine_factor_frames, evaluate_signal,
                              formula_signal, time_splits)
    from ..lab.snapshots import SnapshotStore

    root = str(payload.get('root') or default_root())
    source = payload.get('data')
    if not source:
        raise ValueError('signal_study 需要 data')
    panel = _load_panel(source)
    if _signal_needs_catalog(payload):
        try:
            lab_expr.register_catalog(only=(
                'rsi', 'sma', 'ema', 'atr', 'macd', 'bbands', 'cci', 'adx',
                'obv', 'mfi', 'roc', 'stoch', 'willr'))
        except Exception:                                    # noqa: BLE001
            pass
    horizon = max(1, int(payload.get('horizon') or 1))
    n_groups = max(2, int(payload.get('n_groups') or 5))
    ratios = _signal_ratios(payload)
    purge_flag = _flag_value(payload.get('purge'), True)
    long_short = _flag_value(payload.get('long_short'), True)
    method = str(payload.get('method') or 'spearman').lower()
    if method not in ('spearman', 'pearson'):
        raise ValueError("method 只能是 'spearman' 或 'pearson'")
    cost = float(payload.get('cost') or 0.0)
    timing_window = max(5, int(payload.get('timing_window') or 60))
    periods = int(payload.get('periods') or 0) or infer_periods(panel.dates)
    price_field = str(payload.get('price') or 'close')
    if price_field not in panel.fields:
        price_field = 'close'
    field = panel[price_field]
    label = field.shift(-horizon) / field - 1.0
    specs = payload.get('factors')
    combine_method = str(
        payload.get('combine') or payload.get('combine_method') or 'equal')
    factor_weights: dict = {}
    factor_ics: dict = {}
    expression_text = ''
    factor_name = str(payload.get('name') or '')
    if isinstance(specs, list) and specs:
        frames: dict[str, pd.DataFrame] = {}
        taken: set[str] = set()
        for number, spec in enumerate(specs):
            if isinstance(spec, str):
                spec = {'kind': 'expression', 'expression': spec}
            if not isinstance(spec, dict):
                raise ValueError('factors 每项需要是 spec 字典或表达式字符串')
            wide, name, _key = _analysis_factor(panel, dict(spec))
            if wide is None or wide.empty:
                continue
            base = str(name or f'factor_{number + 1}')
            dedup = base
            suffix = 2
            while dedup in taken:
                dedup = f'{base}#{suffix}'
                suffix += 1
            taken.add(dedup)
            frames[dedup] = wide.reindex(
                index=panel.dates, columns=panel.instruments)
        if not frames:
            raise ValueError('没有有效因子')
        if len(frames) == 1:
            factor_name, factor_wide = next(iter(frames.items()))
        else:
            train_dates = time_splits(
                panel.dates, ratios=ratios, horizon=horizon,
                purge=purge_flag)['train']
            factor_wide, factor_weights, factor_ics = combine_factor_frames(
                frames, label, train_dates, method=combine_method,
                weights=payload.get('weights'))
            factor_name = (str(payload.get('name')
                               or f'combine_{combine_method}'))
    else:
        expression_text = str(
            payload.get('expression') or payload.get('formula') or '').strip()
        if not expression_text:
            expression_text = 'CSRank(Ref($close, 20) / $close - 1)'
        factor_wide, factor_name = formula_signal(
            panel, expression_text, name=payload.get('name'))
        factor_name = factor_name or 'signal'
    direction = payload.get('direction', 1)
    if isinstance(direction, str) and direction.strip().lower() != 'auto':
        try:
            direction = int(direction)
        except ValueError as error:
            raise ValueError('direction 只能是 1 / -1 / auto') from error
    ic_window = int(payload.get('ic_window') or 0) or None
    report = evaluate_signal(
        factor_wide, label=label, horizon=horizon, n_groups=n_groups,
        ratios=ratios, purge=purge_flag, method=method,
        ic_window=ic_window, cost=cost, direction=direction,
        long_short=long_short, timing_window=timing_window,
        periods=periods, name=factor_name)
    params_record = {
        'expression': expression_text,
        'factors': specs if isinstance(specs, list) else [],
        'combine': combine_method,
        'weights': factor_weights,
        'horizon': horizon, 'n_groups': n_groups,
        'ratios': list(ratios), 'purge': purge_flag, 'method': method,
        'ic_window': ic_window, 'cost': cost,
        'direction': report.direction, 'long_short': long_short,
        'timing_window': timing_window, 'price': price_field,
    }
    key = hashlib.sha1(json.dumps(
        {'data': source, 'params': params_record}, sort_keys=True,
        default=str).encode('utf-8')).hexdigest()[:12]
    folder = Path(root) / 'signal_study' / key
    paths = report.save(folder, prefix='signal')
    ledger_id = ''
    try:
        record = Ledger(root).record(
            'research', strategy=report.name, params=params_record,
            metrics=_safe(report.summary), artifacts=paths,
            tags=['signal'])
        ledger_id = record.run_id
    except Exception:                                        # noqa: BLE001
        pass
    snapshot_id = ''
    publish_flag = payload.get('publish', payload.get('snapshot', False))
    if _flag_value(publish_flag, False):
        try:
            data_paths = []
            if isinstance(source, dict) and isinstance(
                    source.get('paths'), dict):
                data_paths = [str(item) for item in source['paths'].values()]
            snapshot = SnapshotStore(root).publish({
                'name': str(payload.get('name') or f'signal_{report.name}'),
                'kind': 'signal',
                'source_run_id': ledger_id,
                'params': params_record,
                'metrics': _safe(report.summary),
                'artifacts': paths,
                'data': data_paths,
                'payload': {
                    'name': report.name, 'mode': report.mode,
                    'direction': report.direction,
                    'horizon': report.horizon, 'n_groups': report.n_groups,
                    'splits': _safe(report.splits),
                    'verdict': _safe(report.verdict),
                    'latest': _safe(report.latest),
                    'factor_weights': _safe(factor_weights),
                    'dates': [str(item) for item in
                              report.portfolio.index[-500:]],
                    'returns': _safe(report.portfolio['long_short_net']
                                     .tail(500).rename('returns')),
                },
            })
            snapshot_id = str(snapshot.get('version_id') or '')
        except Exception:                                    # noqa: BLE001
            snapshot_id = ''
    portfolio_frame = report.portfolio.tail(500)
    ic_frame = report.ic.tail(500)
    if isinstance(portfolio_frame, pd.DataFrame) and not portfolio_frame.empty:
        portfolio_frame = portfolio_frame.reset_index()
    if isinstance(ic_frame, pd.DataFrame) and not ic_frame.empty:
        ic_frame = ic_frame.reset_index()
    files = {Path(str(path)).name: str(path) for path in paths}
    return {
        'key': key,
        'name': report.name,
        'mode': report.mode,
        'direction': report.direction,
        'horizon': report.horizon,
        'n_groups': report.n_groups,
        'summary': _safe(report.summary),
        'splits': _safe(report.splits),
        'split_bounds': _safe(report.split_bounds),
        'groups': _safe(report.groups),
        'verdict': _safe(report.verdict),
        'latest': _safe(report.latest),
        'portfolio': _safe(portfolio_frame),
        'ic': _safe(ic_frame),
        'params': _safe(params_record),
        'weights': _safe(factor_weights),
        'factor_ics': _safe(factor_ics),
        'instruments': list(panel.instruments),
        'files': _safe(paths),
        'values_file': files.get('signal_values.csv', ''),
        'ic_file': files.get('signal_ic.csv', ''),
        'portfolio_file': files.get('signal_portfolio.csv', ''),
        'groups_file': files.get('signal_groups.csv', ''),
        'ledger_run_id': ledger_id,
        'snapshot_id': snapshot_id,
    }


def _summary_curves(panel, factor_wide, name: str, price, horizon: int,
                    n_groups: int) -> dict[str, pd.Series]:
    """每个合约 × 因子 × 分组（Group1..N）的累计收益曲线 ✓"""
    label = _price_label(panel, price, horizon)
    curves: dict[str, pd.Series] = {}
    if label is None:
        return curves
    for instrument in panel.instruments:
        if instrument not in factor_wide.columns or instrument not in label.columns:
            continue
        pair = pd.concat([factor_wide[instrument], label[instrument]], axis=1)
        pair = pair.replace([np.inf, -np.inf], np.nan).dropna()
        if pair.empty:
            continue
        # 单因子在短时间内可能只有 1~2 个不同值（Alpha 因子常见）→
        # 不能因为凑不够 5 档就整张汇总图报错；按实际档数降级 ✓
        unique = int(pair.iloc[:, 0].nunique())
        if unique < 2:
            curves[f'{instrument} · {name} · Group1'] = (
                pair.iloc[:, 1].cumsum())
            continue
        groups_count = max(2, min(int(n_groups), unique, len(pair)))
        groups = pd.qcut(pair.iloc[:, 0].rank(method='first'), groups_count,
                         labels=False, duplicates='drop')
        for group in sorted(pd.unique(groups.dropna())):
            values = pair.iloc[:, 1].where(groups == group, 0.0).cumsum()
            curves[f'{instrument} · {name} · Group{int(group) + 1}'] = values
    return curves


def _safe_class_name(text: str) -> str:
    text = re.sub(r'[^0-9A-Za-z_]', '_', str(text or 'Generated'))
    if not text or text[0].isdigit():
        text = f'Generated_{text}'
    return text[:80]


def _source_looks_like_frame(value: Any) -> bool:
    """源描述是不是单个数据源（而不是 {name: source} 多源映射）✓"""
    return isinstance(value, dict) and any(
        key in value for key in ('path', 'rows', 'values', 'column',
                                 'dates', 'format', 'name'))


def _frame_name_for(source: Any) -> str:
    """数据源 → 默认帧名（`test` / CSV 文件 stem）✓"""
    if isinstance(source, str):
        base = os.path.basename(str(source).replace('\\', '/'))
        stem = os.path.splitext(base)[0]
        return stem or str(source) or 'data'
    if isinstance(source, dict):
        text = str(source.get('name') or source.get('path') or '')
        if text:
            base = os.path.basename(text.replace('\\', '/'))
            stem = os.path.splitext(base)[0]
            return stem or text
    return 'data'


def _lookahead_frames(payload: dict, spec: Any = None) -> dict[str, pd.DataFrame]:
    """未来函数检查的数据装载：frames / data / spec.instruments ✓"""
    raw_frames = payload.get('frames')
    frames: dict[str, pd.DataFrame] = {}
    if isinstance(raw_frames, dict) and raw_frames:
        for name, source in raw_frames.items():
            frame = load_frame(source)
            if frame is not None and not frame.empty:
                frames[str(name)] = frame
        return frames
    data = payload.get('data')
    if data is not None:
        if (isinstance(data, dict) and data and not _source_looks_like_frame(data)):
            for name, source in data.items():
                frame = load_frame(source)
                if frame is not None and not frame.empty:
                    frames[str(name)] = frame
            return frames
        frame = load_frame(data)
        if frame is not None and not frame.empty:
            name = str(payload.get('data_name') or _frame_name_for(data))
            frames[name] = frame
            if isinstance(data, str):
                frames.setdefault(str(data), frame)
        return frames
    if isinstance(spec, dict) and isinstance(spec.get('instruments'), dict):
        for name, source in spec['instruments'].items():
            frame = load_frame(source)
            if frame is None or frame.empty:
                continue
            frames[str(name)] = frame
            if isinstance(source, str):
                frames.setdefault(str(source), frame)
    return frames


def lookahead(payload: dict) -> dict:
    """未来函数检查：截断数据重跑对照 ✓"""
    from .research import run_strategy_lookahead

    raw = dict(payload or {})
    file_path = str(raw.get('file') or '')
    spec_raw = raw.get('spec')
    spec_dict = spec_raw if isinstance(spec_raw, dict) else None
    if not file_path:
        if spec_dict is None:
            raise ValueError('lookahead 需要 file 或 spec')
        generated = strategy_backtest({
            'root': raw.get('root') or '',
            'generate_only': True,
            'spec': spec_dict,
        })
        file_path = str(generated.get('path') or '')
        if not file_path:
            raise ValueError('生成策略失败：没有拿到策略文件路径')
    frames = _lookahead_frames(raw, spec_dict)
    if not frames:
        raise ValueError('lookahead 需要有效的 data / frames')
    try:
        cut_fraction = float(raw.get('cut_fraction') or 0.6)
    except (TypeError, ValueError):
        cut_fraction = 0.6
    if not 0.0 < cut_fraction < 1.0:
        raise ValueError('cut_fraction 必须在 0 和 1 之间')
    try:
        tol = float(raw.get('tol') if raw.get('tol') is not None else 1e-9)
    except (TypeError, ValueError):
        tol = 1e-9
    repeat_raw = raw.get('repeat', True)
    if isinstance(repeat_raw, str):
        repeat = repeat_raw.strip().lower() not in ('0', 'false', 'no', 'off')
    else:
        repeat = bool(repeat_raw)
    result = run_strategy_lookahead(
        file_path, frames, params=raw.get('params') or {},
        cut_fraction=cut_fraction, tol=tol, repeat=repeat)
    return _safe({'ok': True, 'file': file_path, **result})


def strategy_backtest(payload: dict) -> dict:
    """因子分析 → 生成 minibt Strategy → Bt 回测 ✓

    ``spec`` 为 :class:`minibt.lab.strategy_gen.StrategySpec` 的字段；
    返回生成文件、回测指标、权益 / 收益 / 成交产物。
    """
    from ..lab.strategy_gen import StrategySpec, write_strategy
    from .research import run_strategy_slice

    raw = dict(payload.get('spec') or payload or {})
    factors = raw.get('factors') or []
    if len(factors) > 1 and not raw.get('signal_file'):
        combined = factor_combine({
            'data': {'paths': raw.get('instruments') or {}},
            'factors': factors,
            'horizon': raw.get('horizon') or 1,
            'method': raw.get('factor_method') or 'icir',
            'train_ratio': raw.get('factor_train_ratio') or 0.6,
            'n_groups': raw.get('n_groups') or 5,
        })
        raw['signal_file'] = combined.get('signal_file') or ''
    spec = StrategySpec(raw)
    digest = hashlib.sha1(json.dumps(raw, sort_keys=True, default=str)
                          .encode('utf-8')).hexdigest()[:10]
    spec.name = _safe_class_name(raw.get('name')
                                 or f'Generated_{digest}')
    root = _strategy_dir(payload, spec, raw)
    path = write_strategy(str(root), spec)
    if payload.get('generate_only'):
        return {'path': path, 'root': str(root), 'spec': raw,
                'generate_only': True}
    frames = {}
    for name, source in spec.instruments.items():
        try:
            frame = load_frame(source)
        except Exception:                                        # noqa: BLE001
            frame = None
        if frame is not None and not frame.empty:
            frames[str(name)] = frame
            text = str(source)
            if not os.path.isfile(text):
                frames.setdefault(text, frame)
    result = run_strategy_slice(path, frames, with_returns=True)
    strategies = result.get('strategies') or []
    if not strategies:
        raise ValueError('策略回测没有产出结果')
    item = strategies[0]
    root.mkdir(parents=True, exist_ok=True)
    (root / 'backtest.json').write_text(
        json.dumps(_safe(item), ensure_ascii=False, indent=2),
        encoding='utf-8')
    returns_file = root / 'returns.csv'
    equity_file = root / 'equity.csv'
    returns_file.write_text(
        pd.Series(item.get('returns') or [], name='returns')
        .to_csv(index=False), encoding='utf-8-sig')
    equity_file.write_text(
        pd.Series(item.get('equity') or [], name='equity')
        .to_csv(index=False), encoding='utf-8-sig')
    # 生成策略回测也进实验台账（「实验与发布」直接可见）✓
    run_id = ''
    try:
        from ..lab import Ledger
        record = Ledger(str(root.parent)).record(
            'backtest', strategy=spec.name,
            params=_safe(spec.generated_params()),
            metrics=_safe(item.get('metrics') or {}),
            data=[{'name': name, 'source': source}
                  for name, source in spec.instruments.items()],
            artifacts=[path, str(root / 'backtest.json'),
                       str(returns_file), str(equity_file)],
            tags=['generated', 'strategy-lab'],
            notes='生成策略回测')
        run_id = str(record.run_id or '')
    except Exception:                                        # noqa: BLE001
        pass
    return {
        'path': path,
        'root': str(root),
        'run_id': run_id,
        'spec': raw,
        'metrics': _safe(item.get('metrics') or {}),
        'n_trades': len(item.get('trades') or []),
        'n_returns': len(item.get('returns') or []),
        'returns_file': str(returns_file),
        'equity_file': str(equity_file),
        'equity_tail': (item.get('equity') or [])[-8:],
        'returns_tail': (item.get('returns') or [])[-8:],
    }


def migrate_legacy_continuous() -> list[str]:
    """旧版连续合约 → ``~/.minibt/datas``，并刷新 LocalDatas ✓"""
    from minibt.data.tools import rewrite_datas, user_datas_dir

    source_dir = Path(default_root()) / 'continuous'
    if not source_dir.is_dir():
        return []
    target_dir = Path(user_datas_dir())
    target_dir.mkdir(parents=True, exist_ok=True)
    migrated: list[str] = []
    for path in source_dir.glob('*.csv'):
        target = target_dir / path.name
        if target.exists():
            continue
        try:
            shutil.copy2(path, target)
            migrated.append(path.name)
        except OSError:
            continue
    if migrated:
        try:
            rewrite_datas()
        except Exception:                                    # noqa: BLE001
            pass
    return migrated


def roll_contracts_endpoint(payload: dict) -> dict:
    """连续合约：多合约换月拼接 + 复权 ✓"""
    migrate_legacy_continuous()
    from .datahub import roll_contracts

    contracts = payload.get('contracts')
    if not isinstance(contracts, dict) or len(contracts) < 2:
        raise ValueError('连续合约至少需要 2 个合约')
    frames = {}
    for name, source in contracts.items():
        try:
            frames[str(name)] = _frame_with_datetime(load_frame(source))
        except Exception:                                    # noqa: BLE001
            continue
    if len(frames) < 2:
        raise ValueError('有效合约少于 2 个')
    mode = str(payload.get('mode') or 'ratio')
    if mode not in ('none', 'difference', 'ratio'):
        raise ValueError('mode 必须是 none / difference / ratio')
    roll_column = str(payload.get('roll_column') or 'volume')
    switch_ratio = float(payload.get('switch_ratio') or 1.0)
    min_hold = int(payload.get('min_hold') or 0)
    frame = roll_contracts(frames, mode=mode, volume_column=roll_column,
                           switch_ratio=switch_ratio, min_hold=min_hold)
    if frame.empty:
        raise ValueError('连续合约没有数据')
    key = hashlib.sha1(json.dumps(
        {'contracts': contracts, 'mode': mode,
         'roll_column': roll_column, 'switch_ratio': switch_ratio,
         'min_hold': min_hold}, sort_keys=True,
        default=str).encode('utf-8')).hexdigest()[:12]
    # ★ 连续合约放到 minibt 常用本地数据目录，并刷新 LocalDatas 索引：
    #   本地图表 / 生成策略都能按 LocalDatas.<name> 或无路径读取 ✓
    from minibt.data.tools import rewrite_datas, user_datas_dir

    folder = Path(user_datas_dir())
    folder.mkdir(parents=True, exist_ok=True)
    name = f'continuous_{key}'
    path = folder / f'{name}.csv'
    frame.to_csv(path, index=False, encoding='utf-8-sig')
    try:
        rewrite_datas()
    except Exception:                                        # noqa: BLE001
        pass
    return {
        'key': key, 'name': name, 'mode': mode,
        'roll_column': roll_column,
        'switch_ratio': switch_ratio, 'min_hold': min_hold,
        'path': str(path), 'rows': int(len(frame)),
        'start': str(frame['datetime'].iloc[0]),
        'end': str(frame['datetime'].iloc[-1]),
        'symbols': list(frames),
    }


def _library_path(root=None) -> Path:
    return Path(root or default_root()) / 'library.json'


def snapshot(payload: dict) -> dict:
    """不可变研究快照库：publish / list / get / pin / delete_impact / delete / verify ✓"""
    from ..lab.snapshots import SnapshotStore

    raw = dict(payload or {})
    root = str(raw.get('root') or default_root())
    store = SnapshotStore(root)
    action = str(raw.get('action') or 'list')
    if action == 'list':
        items = store.list(
            limit=int(raw.get('limit') or 100),
            name=str(raw.get('name') or ''),
            kind=str(raw.get('kind') or ''),
            as_of=raw.get('as_of'))
        return {'action': action, 'root': root, 'items': _safe(items)}
    if action == 'get':
        version_id = str(raw.get('version_id') or raw.get('id') or '')
        if not version_id:
            raise ValueError('snapshot get 需要 version_id')
        item = store.get(version_id, as_of=raw.get('as_of'))
        if item is None:
            raise ValueError(f'找不到快照 {version_id}')
        return {'action': action, 'item': _safe(item)}
    if action in ('publish', 'save'):
        publish_payload = dict(raw)
        library_id = str(raw.get('library_id') or '')
        if library_id and not raw.get('spec') and not raw.get('run_id'):
            path = _library_path(root)
            found = None
            if path.is_file():
                try:
                    items = json.loads(path.read_text(encoding='utf-8'))
                except (OSError, json.JSONDecodeError):
                    items = []
                if isinstance(items, list):
                    found = next((entry for entry in items
                                  if isinstance(entry, dict)
                                  and str(entry.get('id')) == library_id),
                                 None)
            if found is None:
                raise ValueError(f'找不到库项目 {library_id}')
            if isinstance(found.get('spec'), dict):
                publish_payload.setdefault('spec', found['spec'])
            publish_payload.setdefault('name', found.get('name') or library_id)
            publish_payload.setdefault('kind', found.get('kind') or 'strategy')
            if isinstance(found.get('metrics'), dict):
                publish_payload.setdefault('metrics', found['metrics'])
        record = store.publish(publish_payload)
        return {'action': 'publish', 'version_id': record['version_id'],
                'item': _safe(record)}
    if action == 'delete_impact':
        version_id = str(raw.get('version_id') or raw.get('id') or '')
        if not version_id:
            raise ValueError('snapshot delete_impact 需要 version_id')
        impact = store.delete_impact(version_id)
        return {'action': action, 'impact': _safe(impact)}
    if action == 'delete':
        version_id = str(raw.get('version_id') or raw.get('id') or '')
        if not version_id:
            raise ValueError('snapshot delete 需要 version_id')
        impact = store.delete(version_id, force=bool(raw.get('force')))
        return {'action': action, 'deleted': version_id,
                'impact': _safe(impact)}
    if action in ('pin', 'unpin'):
        version_id = str(raw.get('version_id') or raw.get('id') or '')
        if not version_id:
            raise ValueError(f'snapshot {action} 需要 version_id')
        impact = store.pin(version_id, pinned=(action == 'pin'),
                           name=str(raw.get('name') or 'manual'))
        return {'action': action, 'version_id': version_id,
                'impact': _safe(impact)}
    if action == 'verify':
        version_id = str(raw.get('version_id') or raw.get('id') or '')
        if not version_id:
            raise ValueError('snapshot verify 需要 version_id')
        return {'action': action, 'version_id': version_id,
                'verification': _safe(store.verify(version_id))}
    raise ValueError(
        f'未知 action：{action!r}（list/get/publish/delete_impact/delete/pin/unpin/verify）')


def _snapshot_returns(root: str, version_id: str) -> pd.Series:
    """快照 → 收益序列（优先内嵌 payload，其次产物 returns.csv，并校验 sha256）✓"""
    from ..lab.snapshots import SnapshotStore
    from ..lab.ledger import sha256_file

    store = SnapshotStore(root)
    record = store.get(version_id)
    if record is None:
        raise ValueError(f'找不到快照 {version_id}')
    payload = record.get('payload')
    if isinstance(payload, dict):
        dates = payload.get('dates')
        index = None
        if isinstance(dates, (list, tuple)) and dates:
            try:
                index = pd.to_datetime(list(dates))
            except Exception:                                    # noqa: BLE001
                index = list(dates)
        values = payload.get('returns')
        if isinstance(values, (list, tuple)) and values:
            return (pd.Series([float(item) for item in values], index=index)
                    if index is not None else
                    pd.Series([float(item) for item in values]))
        equity = payload.get('equity')
        if isinstance(equity, (list, tuple)) and equity:
            series = pd.Series([float(item) for item in equity], index=index)
            returns = series.pct_change().replace(
                [np.inf, -np.inf], np.nan).dropna()
            if len(returns):
                return returns
    for entry in record.get('artifacts') or []:
        if not isinstance(entry, dict):
            continue
        path_text = str(entry.get('path') or '')
        if not path_text.endswith(('returns.csv', 'report_normal.csv')):
            continue
        expected = str(entry.get('sha256') or '')
        if expected and os.path.isfile(path_text):
            if sha256_file(path_text) != expected:
                raise ValueError(f'快照产物校验失败：{path_text}')
        frame = load_frame(path_text)
        if frame.empty:
            continue
        columns = [column for column in ('returns', 'net', 'return')
                   if column in frame.columns]
        if columns:
            column = columns[0]
        else:
            numeric = list(frame.select_dtypes(include='number').columns)
            if not numeric:
                continue
            column = numeric[0]
        values = frame[column].astype(float)
        if column == 'return' and 'cost' in frame.columns:
            values = values - frame['cost'].fillna(0.0)
        return values
    raise ValueError(f'快照 {version_id} 没有可用的收益序列')


def library(payload: dict) -> dict:
    """因子 / 策略库：list / save / get / delete ✓"""
    root = str(payload.get('root') or default_root())
    path = _library_path(root)
    action = str(payload.get('action') or 'list')
    items = []
    if path.is_file():
        try:
            items = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            items = []
    if not isinstance(items, list):
        items = []
    if action == 'save':
        spec = payload.get('spec')
        if not isinstance(spec, dict):
            raise ValueError('library save 需要 spec')
        kind = str(payload.get('kind') or spec.get('kind') or 'strategy')
        name = str(payload.get('name') or spec.get('name')
                   or spec.get('label') or 'library-item')
        snapshot_id = str(payload.get('snapshot_id') or
                          payload.get('version_id') or '')
        if snapshot_id:
            from ..lab.snapshots import SnapshotStore
            store = SnapshotStore(str(payload.get('root') or default_root()))
            if store.get(snapshot_id) is None:
                raise ValueError(f'找不到快照 {snapshot_id}')
        item = {
            'id': hashlib.sha1(json.dumps(
                {'kind': kind, 'spec': spec}, sort_keys=True,
                default=str).encode('utf-8')).hexdigest()[:12],
            'name': name, 'kind': kind, 'spec': spec,
            'created_at': datetime.now().isoformat(timespec='seconds'),
        }
        if snapshot_id:
            item['snapshot_id'] = snapshot_id
        old = next((row for row in items
                    if str(row.get('id')) == item['id']), None)
        old_snapshot = str((old or {}).get('snapshot_id') or '')
        items = [old_item for old_item in items
                 if old_item.get('id') != item['id']]
        items.append(item)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        if snapshot_id:
            from ..lab.snapshots import SnapshotStore
            store = SnapshotStore(str(payload.get('root') or default_root()))
            if old_snapshot and old_snapshot != snapshot_id:
                store.remove_reference(old_snapshot, 'library', item['id'])
            store.register_reference(snapshot_id, 'library', item['id'], name)
        return {'action': action, 'item': _safe(item)}
    if action == 'pin':
        key = str(payload.get('id') or payload.get('name') or '')
        version_id = str(payload.get('version_id') or
                         payload.get('snapshot_id') or '')
        if not version_id:
            raise ValueError('library pin 需要 version_id')
        found = next((entry for entry in items
                      if str(entry.get('id')) == key
                      or str(entry.get('name')) == key), None)
        if found is None:
            raise ValueError(f'找不到库项目 {key!r}')
        from ..lab.snapshots import SnapshotStore
        store = SnapshotStore(str(payload.get('root') or default_root()))
        if store.get(version_id) is None:
            raise ValueError(f'找不到快照 {version_id}')
        old_id = str(found.get('snapshot_id') or '')
        if old_id and old_id != version_id:
            store.remove_reference(old_id, 'library', str(found.get('id') or ''))
        found['snapshot_id'] = version_id
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        store.register_reference(version_id, 'library',
                                 str(found.get('id') or ''),
                                 str(found.get('name') or ''))
        return {'action': action, 'item': _safe(found),
                'snapshot_id': version_id}
    if action == 'unpin':
        key = str(payload.get('id') or payload.get('name') or '')
        found = next((entry for entry in items
                      if str(entry.get('id')) == key
                      or str(entry.get('name')) == key), None)
        if found is None:
            raise ValueError(f'找不到库项目 {key!r}')
        old_id = str(found.get('snapshot_id') or '')
        if old_id:
            from ..lab.snapshots import SnapshotStore
            store = SnapshotStore(str(payload.get('root') or default_root()))
            store.remove_reference(old_id, 'library',
                                   str(found.get('id') or ''))
        found.pop('snapshot_id', None)
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        return {'action': action, 'item': _safe(found)}
    if action == 'curves':
        curves = []
        for item in items:
            root = str(item.get('backtest_root') or '')
            if not root:
                continue
            path = Path(root) / 'returns.csv'
            if not path.is_file():
                continue
            try:
                frame = pd.read_csv(path)
                if frame.empty:
                    continue
                column = next((name for name in ('returns', 'net')
                               if name in frame.columns), frame.columns[0])
                values = pd.to_numeric(frame[column], errors='coerce').dropna()
                if values.empty:
                    continue
                equity = (1.0 + values).cumprod()
                step = max(1, len(equity) // 240)
                sampled = equity.iloc[::step]
                curves.append({'id': item.get('id'),
                               'name': item.get('name'),
                               'dates': [str(value) for value in sampled.index],
                               'values': [round(float(v), 6)
                                          for v in sampled]})
            except Exception:                                # noqa: BLE001
                continue
            if len(curves) >= 8:
                break
        return {'action': action, 'curves': curves, 'items': _safe(items)}
    if action == 'backtest_all':
        try:
            from .lab_jobs import emit_progress
        except Exception:                                    # noqa: BLE001
            def emit_progress(*_args, **_kwargs):
                return None
        targets = [item for item in items
                   if item.get('kind') == 'strategy'
                   and isinstance(item.get('spec'), dict)][:10]
        results = []
        changed = False
        for number, item in enumerate(targets):
            emit_progress((number + 1) / max(1, len(targets)) * 100,
                          f'库回测 {number + 1}/{len(targets)}')
            if item.get('kind') != 'strategy':
                continue
            spec = item.get('spec')
            if not isinstance(spec, dict):
                continue
            if len(results) >= 10:
                break
            try:
                result = strategy_backtest({'spec': spec})
                item['metrics'] = result.get('metrics') or {}
                item['backtest_root'] = result.get('root') or ''
                item['last_run_at'] = datetime.now().isoformat(
                    timespec='seconds')
                changed = True
                results.append({'id': item.get('id'), 'ok': True,
                                'metrics': _safe(item['metrics'])})
            except Exception as error:                        # noqa: BLE001
                results.append({'id': item.get('id'), 'ok': False,
                                'error': repr(error)})
        if changed:
            path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                       default=str), encoding='utf-8')
        return {'action': action, 'items': _safe(items),
                'results': results}
    if action == 'backtest':
        key = str(payload.get('id') or '')
        found = next((item for item in items
                      if str(item.get('id')) == key), None)
        if found is None:
            raise ValueError(f'找不到库项目 {key!r}')
        spec = found.get('spec')
        if not isinstance(spec, dict):
            raise ValueError('库项目没有可回测 spec')
        result = strategy_backtest({'spec': spec})
        found['metrics'] = result.get('metrics') or {}
        found['backtest_root'] = result.get('root') or ''
        found['last_run_at'] = datetime.now().isoformat(timespec='seconds')
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        return {'action': action, 'item': _safe(found),
                'items': _safe(items), 'result': _safe(result)}
    if action == 'set_default':
        key = str(payload.get('id') or '')
        kind = str(payload.get('kind') or 'roll')
        found = next((item for item in items
                      if str(item.get('id')) == key), None)
        if found is None:
            raise ValueError(f'找不到模板 {key!r}')
        for item in items:
            if str(item.get('kind')) == kind:
                item['is_default'] = str(item.get('id')) == key
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        return {'action': action, 'templates': _safe(items[-50:])}
    if action == 'clear_default':
        kind = str(payload.get('kind') or '')
        for item in items:
            if not kind or str(item.get('kind')) == kind:
                item['is_default'] = False
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        return {'action': action, 'templates': _safe(items[-50:])}
    if action == 'favorite':
        kind = str(payload.get('kind') or '')
        ids = [str(item) for item in (payload.get('ids') or [])]
        targets = [item for item in items
                   if (not kind or str(item.get('kind')) == kind)
                   and (payload.get('all') or str(item.get('id')) in ids)]
        if not payload.get('all') and not ids:
            key = str(payload.get('id') or '')
            targets = [item for item in items
                       if str(item.get('id')) == key]
        if not targets:
            raise ValueError('找不到要收藏的模板')
        value = bool(payload.get('favorite'))
        for item in targets:
            item['favorite'] = value
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        return {'action': action, 'templates': _safe(items[-50:])}
    if action == 'export_favorites':
        favorites = [{'id': item.get('id'), 'name': item.get('name'),
                      'kind': item.get('kind')}
                     for item in items if item.get('favorite')]
        return {'action': action, 'favorites': _safe(favorites)}
    if action == 'import_favorites':
        ids = {str(item) for item in (payload.get('ids') or [])}
        merge = bool(payload.get('merge'))
        for item in items:
            if merge:
                item['favorite'] = (bool(item.get('favorite'))
                                    or str(item.get('id')) in ids)
            else:
                item['favorite'] = str(item.get('id')) in ids
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        return {'action': action, 'templates': _safe(items[-50:])}
    if action in ('get', 'apply'):
        key = str(payload.get('id') or payload.get('name') or '')
        found = next((item for item in items
                      if str(item.get('id')) == key
                      or str(item.get('name')) == key), None)
        if found is None:
            raise ValueError(f'找不到库项目 {key!r}')
        return {'action': action, 'item': _safe(found)}
    if action == 'rename':
        key = str(payload.get('id') or '')
        name = str(payload.get('name') or '').strip()
        found = next((item for item in items
                      if str(item.get('id')) == key), None)
        if found is None or not name:
            raise ValueError('重命名需要有效 id / name')
        found['name'] = name
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        return {'action': action, 'template': _safe(found),
                'templates': _safe(items)}
    if action == 'delete':
        key = str(payload.get('id') or '')
        old = next((entry for entry in items
                    if str(entry.get('id')) == key), None)
        old_snapshot = str((old or {}).get('snapshot_id') or '')
        items = [item for item in items if str(item.get('id')) != key]
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        if old_snapshot:
            from ..lab.snapshots import SnapshotStore
            SnapshotStore(root).remove_reference(
                old_snapshot, 'library', key)
        return {'action': action, 'deleted': key, 'items': _safe(items)}
    return {'action': action, 'items': _safe(items), 'root': root}


def latest_signal(payload: dict) -> dict:
    """按生成策略 spec 输出最新信号 / 建议仓位 ✓"""
    from ..lab.allocation import combine_signals

    raw = dict(payload.get('spec') or payload or {})
    instruments = raw.get('instruments') or {}
    if not instruments:
        raise ValueError('latest_signal 需要 instruments')
    panel = _load_panel({'paths': instruments})
    signal_file = str(raw.get('signal_file') or '')
    factors = raw.get('factors') or []
    if signal_file and os.path.isfile(signal_file):
        factor_wide = pd.read_csv(signal_file, index_col=0,
                                  parse_dates=True)
        factor_wide.index = pd.to_datetime(factor_wide.index)
        factor_wide = factor_wide.reindex(
            index=panel.dates, columns=panel.instruments)
    elif isinstance(factors, list) and len(factors) > 1:
        frames = {}
        for spec in factors:
            wide, name, _key = _analysis_factor(panel, spec)
            if wide is not None and not wide.empty:
                frames[name] = wide.reindex(
                    index=panel.dates, columns=panel.instruments)
        if not frames:
            raise ValueError('没有有效因子')
        factor_wide = (next(iter(frames.values())) if len(frames) == 1
                       else combine_signals(frames, method='csrank'))
    else:
        spec = raw.get('factor') or (factors[0] if factors else {})
        factor_wide, _name, _key = _analysis_factor(panel, spec)
    factor_wide = factor_wide.dropna(how='all')
    if factor_wide.empty:
        raise ValueError('因子没有最新数据')
    latest = factor_wide.iloc[-1]
    horizon = max(1, int(raw.get('horizon') or 1))
    n_groups = max(2, int(raw.get('n_groups') or 5))
    topk = max(1, int(raw.get('topk') or 1))
    bottomk = max(1, int(raw.get('bottomk') or 1))
    direction = int(raw.get('direction') or 1)
    long_short = bool(raw.get('long_short', True))
    targets = {name: 0.0 for name in panel.instruments}
    reasons = {}
    if len(panel.instruments) == 1:
        series = factor_wide.iloc[:, 0]
        window = max(60, horizon * 20)
        min_periods = max(20, window // 2)
        high = series.rolling(window, min_periods=min_periods).quantile(
            1.0 - 1.0 / n_groups)
        low = series.rolling(window, min_periods=min_periods).quantile(
            1.0 / n_groups)
        value = float(latest.iloc[0])
        if direction > 0:
            is_long = value > float(high.iloc[-1])
            is_short = value < float(low.iloc[-1])
        else:
            is_long = value < float(low.iloc[-1])
            is_short = value > float(high.iloc[-1])
        targets[panel.instruments[0]] = (
            float(direction) if is_long else
            (-float(direction) if long_short and is_short else 0.0))
        reasons[panel.instruments[0]] = (
            f'factor={value:.6g} high={float(high.iloc[-1]):.6g} '
            f'low={float(low.iloc[-1]):.6g}')
    else:
        rank = factor_wide.rank(axis=1, ascending=False, method='first')
        valid = latest.dropna()
        top = rank.iloc[-1].nsmallest(min(topk, len(valid))).index
        bottom = rank.iloc[-1].nlargest(min(bottomk, len(valid))).index
        for name in panel.instruments:
            reasons[name] = f'factor={latest.get(name, float("nan")):.6g}'
        for name in top:
            targets[str(name)] = float(direction)
        if long_short:
            for name in bottom:
                targets[str(name)] = -float(direction)
    close = panel['close'].iloc[-1]
    capital = float(payload.get('capital') or 1_000_000.0)
    settings = raw.get('contract_settings') or {}
    signals = []
    for name, target in targets.items():
        price = float(close.get(name, 0.0) or 0.0)
        contract = settings.get(str(name)) or {}
        multiple = float(contract.get('volume_multiple') or 1.0)
        margin_rate = float(contract.get('margin_rate') or 0.05)
        margin = price * multiple * margin_rate
        lots = 0
        if target and price > 0:
            lots = max(1, int(capital * 0.1 / max(margin, 1e-9)))
        signals.append({
            'instrument': str(name), 'target': float(target),
            'latest_price': price, 'suggested_lots': lots,
            'margin_per_lot': margin, 'reason': reasons.get(name, ''),
        })
    active = [item for item in signals if item['target']]
    if not active:
        advice = '空仓 / 等待信号'
    elif all(item['target'] > 0 for item in active):
        advice = '偏多'
    elif all(item['target'] < 0 for item in active):
        advice = '偏空'
    else:
        advice = '多空混合'
    return {'as_of': str(factor_wide.index[-1]), 'advice': advice,
            'signals': signals, 'capital': capital}


def _candidates_path(root=None) -> Path:
    return Path(root or default_root()) / 'candidates.json'


def candidates(payload: dict) -> dict:
    """发布候选：list / add / remove / check ✓"""
    from ..lab import check_stage
    from ..lab.ledger import Ledger

    root = str(payload.get('root') or default_root())
    path = _candidates_path(root)
    action = str(payload.get('action') or 'list')
    items = []
    if path.is_file():
        try:
            items = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            items = []
    if not isinstance(items, list):
        items = []
    if action == 'add':
        run_id = str(payload.get('run_id') or '')
        library_id = str(payload.get('library_id') or '')
        if library_id and not run_id:
            lib_path = _library_path(root)
            library_items = []
            if lib_path.is_file():
                try:
                    library_items = json.loads(
                        lib_path.read_text(encoding='utf-8'))
                except (OSError, json.JSONDecodeError):
                    library_items = []
            found = next((entry for entry in library_items
                          if str(entry.get('id')) == library_id), None)
            if found is None:
                raise ValueError(f'找不到库项目 {library_id}')
            item = {
                'run_id': '', 'library_id': library_id,
                'name': found.get('name') or library_id,
                'added_at': datetime.now().isoformat(timespec='seconds'),
                'metrics': _safe(found.get('metrics') or {}),
                'spec': _safe(found.get('spec') or {}),
            }
        else:
            record = Ledger(root).get(run_id)
            if record is None:
                raise ValueError(f'找不到实验 {run_id}')
            item = {
                'run_id': run_id, 'name': record.strategy or run_id,
                'added_at': datetime.now().isoformat(timespec='seconds'),
                'metrics': _safe(record.metrics),
            }
        items = [entry for entry in items
                 if entry.get('run_id') != run_id] + [item]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        return {'action': action, 'candidate': item}
    if action == 'remove':
        run_id = str(payload.get('run_id') or '')
        items = [entry for entry in items
                 if entry.get('run_id') != run_id]
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        return {'action': action, 'candidates': _safe(items)}
    if action == 'check':
        for item in items:
            report = check_stage('backtest', item.get('metrics') or {})
            item['check'] = _safe(report.summary())
        return {'action': action, 'candidates': _safe(items)}
    if action == 'report':
        from html import escape
        lines = ['# 发布候选检查单', '']
        context = payload.get('context') or {}
        if isinstance(context, dict) and context:
            lines += ['## 当前研究结论', '']
            verdict = context.get('verdict') or {}
            if verdict.get('label'):
                lines.append(f"- 综合：{verdict.get('label')}")
            of = context.get('overfit') or {}
            if of:
                lines.append(f"- DSR：{(of.get('dsr') or {}).get('dsr', '—')}")
                lines.append(f"- PBO：{(of.get('pbo') or {}).get('pbo', '—')}")
            scan = context.get('scan') or {}
            if scan:
                plateau = scan.get('plateau') or {}
                lines.append(f"- 参数扫描：{plateau.get('verdict', '—')}")
            wf = context.get('walkforward') or {}
            if wf:
                summary = wf.get('summary') or {}
                lines.append(f"- WF 夏普：{summary.get('sharpe', '—')}")
                lines.append(f"- WF 窗口：{summary.get('n_windows', '—')}")
            portfolio = context.get('portfolio') or {}
            if portfolio:
                metrics = portfolio.get('metrics') or {}
                lines.append(f"- 组合净收益：{metrics.get('net_return', '—')}")
                lines.append(f"- 组合回撤：{metrics.get('max_drawdown', '—')}")
            lines.append('')
        for item in items:
            report = check_stage('backtest', item.get('metrics') or {})
            item['check'] = _safe(report.summary())
            lines += [f"## {item.get('name') or item.get('run_id')}", '',
                      f"- run_id: {item.get('run_id') or '—'}",
                      f"- library_id: {item.get('library_id') or '—'}",
                      f"- 通过: {report.passed}",
                      '', '### 指标', '']
            for key, value in (item.get('metrics') or {}).items():
                lines.append(f"- {key}: {_fmt(value)}")
            lines += ['', '### 门槛', '']
            for failure in report.failures():
                lines.append(f"  - {failure.get('reason')}")
            lines.append('')
        text = chr(10).join(lines)
        html = ('<!doctype html><html><head><meta charset="utf-8">'
                '<title>发布候选检查单</title><style>body{font:13px/1.6 '
                'sans-serif;max-width:900px;margin:30px auto;padding:0 24px}'
                'pre{white-space:pre-wrap;background:#f6f8fa;padding:16px;'
                'border-radius:8px}@media print{pre{background:none}}'
                '</style></head><body><h1>发布候选检查单</h1><pre>'
                + escape(text) + '</pre></body></html>')
        folder = Path(root) / 'reports'
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / 'candidates_checklist.html'
        path.write_text(html, encoding='utf-8')
        return {'action': action, 'candidates': _safe(items),
                'path': str(path), 'markdown': text, 'html': html}
    return {'action': action, 'candidates': _safe(items),
            'root': root}


def _templates_path(root=None) -> Path:
    return Path(root or default_root()) / 'templates.json'


def gpg_action(payload: dict) -> dict:
    """GPG 签名 / 验签 / 公钥管理（本机 gnupg）✓"""
    action = str(payload.get('action') or 'status')

    def run(args, text=None):
        try:
            return subprocess.run(
                ['gpg', '--batch', '--yes', *args],
                input=text, text=True, capture_output=True, timeout=30)
        except FileNotFoundError:
            raise ValueError('未安装 gpg（GnuPG）') from None
        except subprocess.TimeoutExpired:
            raise ValueError('gpg 执行超时') from None

    if action == 'generate_key':
        from .lab_jobs import emit_progress
        stage = '准备密钥参数'
        emit_progress(10, stage)
        name = str(payload.get('name') or '').strip()
        email = str(payload.get('email') or '').strip()
        if not name or not email or '\n' in name or '\n' in email:
            raise ValueError(f'{stage}失败：需要有效的 name / email')
        params = ('%no-protection\nKey-Type: eddsa\nKey-Curve: ed25519\n'
                  f'Name-Real: {name}\nName-Email: {email}\n'
                  'Expire-Date: 1y\n%commit\n')
        stage = '生成 Ed25519 密钥'
        emit_progress(35, stage)
        result = run(['--gen-key'], params)
        if result.returncode != 0:
            raise ValueError(f'{stage}失败（exit {result.returncode}）：'
                             + (result.stderr or '未知错误'))
        stage = '刷新公钥列表'
        emit_progress(80, stage)
        return {'action': action, 'ok': True, 'keys': _gpg_keys(run)}
    if action == 'delete_key':
        from .lab_jobs import emit_progress
        stage = '导出公钥备份'
        emit_progress(15, stage)
        key = str(payload.get('key') or '')
        if not key:
            raise ValueError('delete_key 需要 key')
        backup = run(['--armor', '--export', key])
        backup_path = ''
        if backup.returncode == 0 and backup.stdout:
            folder = Path(default_root()) / 'gpg_backups'
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            backup_path = str(folder / f'{key}_{stamp}.asc')
            Path(backup_path).write_text(backup.stdout, encoding='utf-8')
        stage = '删除密钥'
        emit_progress(55, stage)
        result = run(['--delete-secret-and-public-key', key])
        if result.returncode != 0:
            result = run(['--delete-key', key])
        if result.returncode != 0:
            raise ValueError(f'{stage}失败（exit {result.returncode}）：'
                             + (result.stderr or '未知错误'))
        return {'action': action, 'ok': True, 'keys': _gpg_keys(run),
                'backup': backup.stdout if backup.returncode == 0 else '',
                'backup_path': backup_path}
    if action == 'log':
        path = Path(default_root()) / 'gpg.log'
        if not path.is_file():
            return {'action': action, 'log': ''}
        lines = path.read_text(encoding='utf-8', errors='replace')
        lines = lines.splitlines()[-2000:]
        return {'action': action, 'log': chr(10).join(lines)}
    if action == 'append_log':
        text = str(payload.get('text') or '')
        if not text:
            raise ValueError('append_log 需要 text')
        path = Path(default_root()) / 'gpg.log'
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a', encoding='utf-8') as handle:
            handle.write(f'{datetime.now().isoformat(timespec="seconds")} '
                         f'{text}\n')
        return {'action': action, 'ok': True}
    if action == 'clear_log':
        path = Path(default_root()) / 'gpg.log'
        try:
            path.unlink(missing_ok=True)
        except OSError:
            raise ValueError('清空 gpg.log 失败') from None
        return {'action': action, 'log': ''}
    if action == 'backups':
        folder = Path(default_root()) / 'gpg_backups'
        rows = []
        if folder.is_dir():
            for path in sorted(folder.glob('*.asc'),
                               key=lambda item: item.stat().st_mtime,
                               reverse=True):
                stat = path.stat()
                rows.append({'name': path.name, 'path': str(path),
                             'size': stat.st_size,
                             'updated': datetime.fromtimestamp(
                                 stat.st_mtime).isoformat(timespec='seconds')})
        return {'action': action, 'backups': rows}
    if action == 'restore_backup':
        name = Path(str(payload.get('name') or '')).name
        if not name or not name.endswith('.asc'):
            raise ValueError('restore_backup 需要 .asc 文件名')
        path = Path(default_root()) / 'gpg_backups' / name
        if not path.is_file():
            raise ValueError(f'找不到备份 {name}')
        armor = path.read_text(encoding='utf-8')
        if ('BEGIN PGP PUBLIC KEY BLOCK' not in armor
                and 'BEGIN PGP PRIVATE KEY BLOCK' not in armor):
            raise ValueError(f'备份 {name} 不是 PGP 密钥文件')
        check = run(['--list-packets'], armor)
        if check.returncode != 0:
            raise ValueError(f'备份 {name} 校验失败：'
                             + (check.stderr or '无效 PGP 数据'))
        before = {str(item.get('key')) for item in _gpg_keys(run)}
        result = run(['--import'], armor)
        if result.returncode != 0:
            raise ValueError(result.stderr or '恢复 GPG 备份失败')
        keys = _gpg_keys(run)
        restored = next((item for item in keys
                         if str(item.get('key')) not in before), None)
        return {'action': action, 'ok': True, 'keys': keys,
                'restored': restored or (keys[0] if keys else None)}
    if action == 'status':
        result = run(['--version'])
        env_level = os.environ.get('MINIBT_GPG_CANCEL_LOG_LEVEL')
        level = str(env_level or 'WARN').upper()
        if level not in ('INFO', 'WARN', 'ERROR'):
            level = 'WARN'
        return {'action': action, 'available': result.returncode == 0,
                'version': (result.stdout or '').splitlines()[0]
                if result.stdout else '',
                'keys': _gpg_keys(run),
                'cancel_log_level': level,
                'cancel_log_level_env': bool(env_level)}
    if action in ('keys', 'list'):
        return {'action': action, 'keys': _gpg_keys(run)}
    if action == 'export_key':
        key = str(payload.get('key') or '')
        if not key:
            raise ValueError('export_key 需要 key')
        result = run(['--armor', '--export', key])
        if result.returncode != 0 or not result.stdout:
            raise ValueError(result.stderr or '导出公钥失败')
        return {'action': action, 'key': key, 'armor': result.stdout}
    if action == 'import_key':
        armor = str(payload.get('armor') or '')
        if 'BEGIN PGP PUBLIC KEY BLOCK' not in armor:
            raise ValueError('import_key 需要 ASCII armor 公钥')
        result = run(['--import'], armor)
        if result.returncode != 0:
            raise ValueError(result.stderr or '导入公钥失败')
        return {'action': action, 'ok': True, 'stderr': result.stderr}
    if action == 'sign_zip':
        files = payload.get('files') or []
        if not isinstance(files, list) or not files:
            raise ValueError('sign_zip 需要 files')
        key = str(payload.get('key') or '')
        with tempfile.TemporaryDirectory() as folder:
            checksum = Path(folder) / 'SHA1SUMS.txt'
            checksum.write_text(str(payload.get('checksum') or ''),
                                encoding='utf-8')
            signature = Path(folder) / 'SIGNATURE.gpg.asc'
            args = ['--armor', '--detach-sign', '--output', str(signature)]
            if key:
                args += ['--local-user', key]
            args.append(str(checksum))
            result = run(args)
            if result.returncode != 0:
                raise ValueError(result.stderr or 'GPG 签名失败')
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w',
                                 compression=zipfile.ZIP_DEFLATED) as archive:
                for file in files:
                    name = Path(str((file or {}).get('name') or '')).name
                    if not name:
                        continue
                    archive.writestr(name, str((file or {}).get('content') or ''))
                archive.write(checksum, arcname='SHA1SUMS.txt')
                archive.write(signature, arcname='SIGNATURE.gpg.asc')
            verify = run(['--verify', str(signature), str(checksum)])
            return {'action': action, 'key': key or 'default',
                    'zip_base64': base64.b64encode(buffer.getvalue()).decode(),
                    'signature': signature.read_text(encoding='utf-8'),
                    'verified': verify.returncode == 0}
    if action == 'sign':
        text = str(payload.get('text') or '')
        key = str(payload.get('key') or '')
        if not text:
            raise ValueError('sign 需要 text')
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'message.txt'
            target = Path(folder) / 'message.asc'
            source.write_text(text, encoding='utf-8')
            args = ['--armor', '--detach-sign', '--output', str(target)]
            if key:
                args += ['--local-user', key]
            args.append(str(source))
            result = run(args)
            if result.returncode != 0:
                raise ValueError(result.stderr or 'GPG 签名失败')
            return {'action': action, 'signature': target.read_text(
                encoding='utf-8'), 'key': key or 'default'}
    if action == 'verify':
        text = str(payload.get('text') or '')
        signature = str(payload.get('signature') or '')
        if not text or not signature:
            raise ValueError('verify 需要 text / signature')
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'message.txt'
            sig = Path(folder) / 'message.asc'
            source.write_text(text, encoding='utf-8')
            sig.write_text(signature, encoding='utf-8')
            result = run(['--verify', str(sig), str(source)])
            return {'action': action, 'ok': result.returncode == 0,
                    'stderr': result.stderr}
    raise ValueError(f'未知 GPG action：{action!r}')


def _gpg_keys(run) -> list[dict]:
    result = run(['--list-keys', '--with-colons'])
    if result.returncode != 0:
        raise ValueError(result.stderr or '列公钥失败')
    keys = []
    current = None
    for line in (result.stdout or '').splitlines():
        fields = line.split(':')
        if fields and fields[0] == 'pub' and len(fields) > 4:
            current = {'key': fields[4], 'created': fields[5],
                       'uid': ''}
            keys.append(current)
        elif fields and fields[0] == 'uid' and current is not None:
            current['uid'] = fields[9] if len(fields) > 9 else ''
        elif fields and fields[0] == 'fpr' and current is not None:
            current['fingerprint'] = fields[9] if len(fields) > 9 else ''
    return keys


def templates(payload: dict) -> dict:
    """实验模板：保存 / 列出 / 删除 / 套用 spec ✓"""
    path = _templates_path(payload.get('root'))
    action = str(payload.get('action') or 'list')
    items = []
    if path.is_file():
        try:
            items = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            items = []
    if not isinstance(items, list):
        items = []
    if action == 'list':
        return {'action': action, 'templates': _safe(items[-50:])}
    if action == 'save':
        spec = payload.get('spec')
        kind = str(payload.get('kind') or ('strategy' if spec else 'risk_budget'))
        data = spec if isinstance(spec, dict) else {
            'budgets': payload.get('budgets') or [],
            'names': payload.get('names') or [],
        }
        if not data:
            raise ValueError('模板需要 spec / budgets')
        name = str(payload.get('name') or (spec or {}).get('name')
                   or 'template')
        template = {
            'id': hashlib.sha1(json.dumps(
                {'kind': kind, 'data': data}, sort_keys=True, default=str)
                .encode('utf-8')).hexdigest()[:12],
            'name': name, 'kind': kind, 'data': data,
            'created_at': datetime.now().isoformat(timespec='seconds'),
            'spec': spec if isinstance(spec, dict) else None,
            'budgets': data.get('budgets') if isinstance(data, dict) else None,
            'names': data.get('names') if isinstance(data, dict) else None,
        }
        items = [item for item in items
                 if item.get('id') != template['id']]
        items.append(template)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        return {'action': action, 'template': _safe(template)}
    if action in ('get', 'apply'):
        key = str(payload.get('id') or payload.get('name') or '')
        found = next((item for item in items
                      if str(item.get('id')) == key
                      or str(item.get('name')) == key), None)
        if found is None:
            raise ValueError(f'找不到模板 {key!r}')
        return {'action': action, 'template': _safe(found)}
    if action == 'delete':
        key = str(payload.get('id') or '')
        items = [item for item in items if str(item.get('id')) != key]
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        return {'action': action, 'deleted': key, 'templates': _safe(items)}
    raise ValueError(f'未知模板 action：{action!r}')


def research_report(payload: dict) -> dict:
    """从台账记录生成 Markdown 研究报告 ✓"""
    from ..lab.ledger import Ledger

    root = str(payload.get('root') or default_root())
    run_id = str(payload.get('run_id') or '')
    if not run_id:
        raise ValueError('report 需要 run_id')
    record = Ledger(root).get(run_id)
    if record is None:
        raise ValueError(f'找不到实验 {run_id}')
    folder = Path(root) / 'reports'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{run_id}.md'
    lines = [f'# 实验报告：{record.strategy or run_id}', '',
             f'- run_id：`{record.run_id}`',
             f'- 阶段：{record.stage}',
             f'- 时间：{record.created_at}', '',
             '## 参数', '']
    for key, value in (record.params or {}).items():
        lines.append(f'- {key}: {value}')
    lines += ['', '## 指标', '']
    for key, value in (record.metrics or {}).items():
        lines.append(f'- {key}: {_fmt(value)}')
    lines += ['', '## 数据', '']
    for item in record.data or []:
        lines.append(f'- {item}')
    lines += ['', '## 产物', '']
    for item in record.artifacts or []:
        lines.append(f'- `{item}`')
    lookahead = payload.get('lookahead')
    if isinstance(lookahead, dict):
        lines += ['', '## 未来函数检查', '',
                  f"- 状态：{lookahead.get('status', '—')}",
                  f"- 截断位置：{lookahead.get('cut_bar', '—')}"
                  f"（{lookahead.get('cut_date', '—')}）",
                  f"- 范围：{lookahead.get('scope', '—')}",
                  f"- 说明：{lookahead.get('description', '—')}"]
        for item in (lookahead.get('mismatches') or [])[:10]:
            lines.append(f"- 差异：{item}")
    lines += ['', '## 备注', '', record.notes or '—', '']
    text = chr(10).join(lines)
    fmt = str(payload.get('format') or 'md').lower()
    html = ''
    from html import escape

    def _html_table(data):
        if not data:
            return '<p>—</p>'
        rows = ''.join(
            f'<tr><th>{escape(str(key))}</th><td>{escape(str(value))}</td></tr>'
            for key, value in data.items())
        return f'<table>{rows}</table>'

    style = payload.get('pdf_style') or {}
    if not isinstance(style, dict):
        style = {}
    header_text = str(style.get('header') or
                      f'{record.strategy or run_id} · '
                      f'{str(record.created_at)[:10]}')
    footer_text = str(style.get('footer') or '')
    margin = str(style.get('margin') or '16mm')
    logo = str(style.get('logo') or '')
    logo_position = str(style.get('logo_position') or 'left')
    if logo_position not in ('left', 'center', 'right', 'none'):
        logo_position = 'left'
    logo_width = str(style.get('logo_width') or '42mm')
    if not re.fullmatch(r'\d+(?:\.\d+)?(?:mm|cm|in|px)', logo_width):
        logo_width = '42mm'
    logo_height = str(style.get('logo_height') or '10mm')
    if not re.fullmatch(r'\d+(?:\.\d+)?(?:mm|cm|in|px)', logo_height):
        logo_height = '10mm'
    try:
        logo_opacity = min(1.0, max(0.0, float(style.get('logo_opacity', 1))))
    except (TypeError, ValueError):
        logo_opacity = 1.0
    logo_fit = str(style.get('logo_fit') or 'contain')
    if logo_fit not in ('contain', 'cover', 'fill'):
        logo_fit = 'contain'
    logo_align = str(style.get('logo_align') or 'center')
    if logo_align not in ('left', 'center', 'right'):
        logo_align = 'center'
    page_html = ('<!doctype html><html><head><meta charset="utf-8">'
                 f'<title>{escape(run_id)}</title><style>'
                 'body{font:13px/1.65 -apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;'
                 'color:#1f2329;max-width:980px;margin:28px auto;padding:0 24px}'
                 'h1{font-size:24px;border-bottom:2px solid #e5e7eb;padding-bottom:10px}'
                 'h2{font-size:17px;margin-top:22px}'
                 'table{border-collapse:collapse;width:100%;margin:8px 0}'
                 'th,td{text-align:left;border-bottom:1px solid #e5e7eb;padding:5px 8px}'
                 'th{color:#6b7280;font-weight:500;width:36%}pre{white-space:pre-wrap}'
                 'tr:nth-child(even){background:#fafafa}'
                 '@page{margin:' + escape(margin) + ';@top-right{content:"' + escape(header_text).replace('"', '\\"') + '";font-size:10px;color:#6b7280}@bottom-center{content:"' + (escape(footer_text) + ' ' if footer_text else '') + '第 " counter(page) " 页 / 共 " counter(pages) " 页";font-size:10px;color:#6b7280}}'
                 '.logo{height:' + logo_height + ';width:auto;max-width:220px;'
                 'margin-bottom:18px;opacity:' + str(logo_opacity)
                 + ';object-fit:' + logo_fit
                 + ';object-position:' + logo_align + ';}'
                 + (('@top-' + logo_position
                     + '{content:"";background-image:url("'
                     + logo.replace('"', '%22')
                     + '");background-repeat:no-repeat;background-size:'
                     + ('100% 100%' if logo_fit == 'fill' else logo_fit)
                     + ';background-position:' + logo_align + ';'
                     'width:' + logo_width + ';height:' + logo_height
                     + ';opacity:' + str(logo_opacity) + '}')
                    if logo and logo_position != 'none' else '')
                 + '@media print{body{margin:0;max-width:none}h2{page-break-after:avoid}}'
                 '.cover{page-break-after:always;padding-top:80px}'
                 '.cover h1{font-size:32px;border:0}'
                 '.toc{background:#f8fafc;padding:12px 18px;border-radius:8px}'
                 '.toc a{color:inherit;text-decoration:none}'
                 '.toc a::after{display:none}'
                 '@media print{.toc a::after{display:inline;float:right;'
                 'content:target-counter(attr(href),page)}}'
                 '</style></head><body>'
                 '<section class="cover">'
                 + (f'<img class="logo" src="{escape(logo)}">'
                    if logo else '') +
                 '<h1>实验报告</h1>'
                 f'<h2>{escape(record.strategy or run_id)}</h2>'
                 f'<p>run_id: {escape(record.run_id)}</p>'
                 f'<p>阶段: {escape(record.stage)}</p>'
                 f'<p>时间: {escape(str(record.created_at))}</p></section>'
                 '<h2>目录</h2><div class="toc"><ol>'
                 '<li><a href="#metrics">指标</a></li>'
                 '<li><a href="#params">参数</a></li>'
                 '<li><a href="#data">数据</a></li>'
                 '<li><a href="#artifacts">产物</a></li>'
                 '<li><a href="#notes">备注</a></li></ol></div>'
                 '<h2 id="metrics">指标</h2>' + _html_table(record.metrics) +
                 '<h2 id="params">参数</h2>' + _html_table(record.params) +
                 '<h2 id="data">数据</h2><pre>' + escape(str(record.data or [])) +
                 '</pre><h2 id="artifacts">产物</h2><pre>' +
                 escape(str(record.artifacts or [])) + '</pre>' +
                 ('<h2 id="lookahead">未来函数检查</h2><pre>' +
                  escape(json.dumps(lookahead, ensure_ascii=False,
                                    default=str)) + '</pre>'
                  if isinstance(lookahead, dict) else '') +
                 '<h2 id="notes">备注</h2><pre>' + escape(record.notes or '—') +
                 '</pre></body></html>')
    if fmt == 'pdf':
        try:
            from weasyprint import HTML  # type: ignore
            path = folder / f'{run_id}.pdf'
            HTML(string=page_html).write_pdf(str(path))
            return {'run_id': run_id, 'path': str(path), 'format': 'pdf',
                    'markdown': text, 'record': _safe(record.to_dict())}
        except ImportError:
            raise ValueError(
                '未安装 PDF 库（weasyprint / reportlab / fpdf）；'
                '请先使用 HTML 打印，或安装依赖后重试') from None
    if fmt == 'html':
        path = folder / f'{run_id}.html'
        html = page_html
        path.write_text(html, encoding='utf-8')
    else:
        path = folder / f'{run_id}.md'
        path.write_text(text, encoding='utf-8')
    return {'run_id': run_id, 'path': str(path), 'format': fmt,
            'markdown': text, 'html': html,
            'record': _safe(record.to_dict())}


def _snapshot_spec(record: dict) -> dict | None:
    """从快照本身 / 产物 JSON 里找生成策略 spec ✓"""
    spec = record.get('spec')
    if isinstance(spec, dict) and spec.get('factor') and spec.get('instruments'):
        return spec
    for entry in record.get('artifacts') or []:
        if not isinstance(entry, dict):
            continue
        path_text = str(entry.get('path') or '')
        if not path_text.lower().endswith('.json') or not os.path.isfile(path_text):
            continue
        try:
            raw = json.loads(Path(path_text).read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            continue
        candidate = raw.get('spec') if isinstance(raw, dict) else None
        if not isinstance(candidate, dict):
            candidate = raw if isinstance(raw, dict) else None
        if (isinstance(candidate, dict) and candidate.get('factor')
                and candidate.get('instruments')):
            return candidate
    return None


def _reproduce_snapshot(payload: dict, root: str, version_id: str) -> dict:
    """按不可变快照的 pinned 清单复现 ✓"""
    from ..lab.snapshots import SnapshotStore

    store = SnapshotStore(root)
    record = store.get(version_id)
    if record is None:
        raise ValueError(f'找不到快照 {version_id}')
    verification = store.verify(version_id)
    if not verification.get('ok'):
        detail = '；'.join(
            f"{item.get('kind')}:{item.get('path')}"
            for item in (verification.get('mismatches') or [])[:3])
        raise ValueError(f'快照数据校验失败：{detail}')
    spec = _snapshot_spec(record)
    if not isinstance(spec, dict):
        raise ValueError(f'快照 {version_id} 没有可复现的生成策略 spec')
    output_root = str(payload.get('output_root') or '')
    if not output_root:
        output_root = str(Path(root) / 'reproduced' / version_id)
    result = strategy_backtest({'root': output_root, 'spec': spec})
    provenance = record.get('provenance') or {}
    return {
        'ok': True,
        'version_id': version_id,
        'spec': spec,
        'verification': verification,
        'manifest': provenance.get('data') or [],
        'code': provenance.get('code') or {},
        'result': result,
    }


def reproduce(payload: dict) -> dict:
    """从台账记录 / 不可变快照找到生成策略 spec 并重跑 ✓"""
    from ..lab.ledger import Ledger

    root = str(payload.get('root') or default_root())
    version_id = str(payload.get('version_id') or
                   payload.get('snapshot_id') or '')
    if version_id:
        return _reproduce_snapshot(payload, root, version_id)
    run_id = str(payload.get('run_id') or '')
    if not run_id:
        raise ValueError('reproduce 需要 run_id 或 version_id')
    record = Ledger(root).get(run_id)
    if record is None:
        raise ValueError(f'找不到实验 {run_id}')
    for artifact in record.artifacts:
        path = Path(str(artifact))
        if path.suffix.lower() != '.json' or not path.is_file():
            continue
        try:
            raw = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            continue
        spec = raw.get('spec') if isinstance(raw.get('spec'), dict) else raw
        if (not isinstance(spec, dict) or not spec.get('factor')
                or not spec.get('instruments')):
            continue
        result = strategy_backtest({
            'root': str(path.parent), 'spec': spec})
        return {'ok': True, 'run_id': run_id, 'spec': spec,
                'result': result}
    raise ValueError(f'实验 {run_id} 没有可复现的生成策略 spec')


def notebook_action(payload: dict) -> dict:
    """研究 Notebook：list / get / save / delete / bind / run / extract ✓"""
    from . import notebook as nb

    raw = dict(payload or {})
    root = str(raw.get('root') or default_root())
    action = str(raw.get('action') or 'list').strip().lower()
    if action == 'list':
        return {'action': action, 'root': root,
                'items': _safe(nb.list_notebooks(root))}
    if action == 'get':
        notebook_id = str(raw.get('id') or raw.get('notebook_id') or '')
        if not notebook_id:
            raise ValueError('notebook get 需要 id')
        return {'action': action,
                'notebook': _safe(nb.load_notebook(root, notebook_id))}
    if action == 'save':
        notebook = nb.save_notebook(root, raw)
        return {'action': action, 'notebook': _safe(notebook),
                'items': _safe(nb.list_notebooks(root))}
    if action == 'delete':
        notebook_id = str(raw.get('id') or raw.get('notebook_id') or '')
        if not notebook_id:
            raise ValueError('notebook delete 需要 id')
        return {'action': action,
                **_safe(nb.delete_notebook(root, notebook_id))}
    if action == 'bind':
        return {'action': action,
                **_safe(nb.bind_notebook(root, raw))}
    if action == 'run':
        notebook_id = str(raw.get('id') or raw.get('notebook_id') or '')
        cell_id = str(raw.get('cell_id') or '')
        notebook = None
        code = str(raw.get('code') or '')
        if notebook_id:
            notebook = nb.load_notebook(root, notebook_id)
            if not code and cell_id:
                cell = next((item for item in notebook.get('cells') or []
                             if str(item.get('id')) == cell_id), None)
                if cell is None:
                    raise ValueError(f'找不到单元格 {cell_id}')
                code = str(cell.get('source') or '')
        if not code:
            raise ValueError('notebook run 需要 code 或 id + cell_id')
        run_id = str(raw.get('run_id') or '')
        version_id = str(raw.get('version_id') or raw.get('snapshot_id')
                         or '')
        if not run_id and not version_id and notebook:
            run_id = str(notebook.get('bound_run_id') or '')
            version_id = str(notebook.get('bound_version_id') or '')
        context = nb.resolve_run_context(
            root, run_id=run_id, version_id=version_id)
        frame = None
        if raw.get('data') is not None:
            try:
                frame = load_frame(raw.get('data'))
            except Exception:                                    # noqa: BLE001
                frame = None
        execution = nb.execute_cell(
            code, timeout=raw.get('timeout'), context=context, frame=frame)
        saved = None
        if notebook is not None and cell_id:
            cells = list(notebook.get('cells') or [])
            for cell in cells:
                if str(cell.get('id')) != cell_id:
                    continue
                cell['output'] = _safe(execution)
                cell['updated_at'] = __import__('time').strftime(
                    '%Y-%m-%dT%H:%M:%S')
                break
            notebook['cells'] = cells
            saved = nb.save_notebook(root, notebook)
        return {
            'action': action, 'ok': bool(execution.get('ok')),
            'cell_id': cell_id, 'output': _safe(execution),
            'notebook': _safe(saved) if saved is not None else None,
        }
    if action == 'extract':
        kind = str(raw.get('kind') or 'indicator')
        name = str(raw.get('name') or 'NotebookItem')
        code = str(raw.get('code') or '')
        notebook_id = str(raw.get('id') or raw.get('notebook_id') or '')
        cell_id = str(raw.get('cell_id') or '')
        if not code and notebook_id and cell_id:
            notebook = nb.load_notebook(root, notebook_id)
            cell = next((item for item in notebook.get('cells') or []
                         if str(item.get('id')) == cell_id), None)
            if cell is None:
                raise ValueError(f'找不到单元格 {cell_id}')
            code = str(cell.get('source') or '')
        if not code:
            raise ValueError('notebook extract 需要 code')
        result = nb.extract_cell(
            kind, name, code,
            overwrite=_flag_value(raw.get('overwrite'), False),
            description=str(raw.get('description') or ''))
        return {'action': action, **_safe(result),
                'notebook_id': notebook_id, 'cell_id': cell_id}
    raise ValueError(
        f'未知 action：{action!r}（list/get/save/delete/bind/run/extract）')


def apply_run(payload: dict) -> dict:
    """Apply run：还原历史 run / 快照为可编辑参数与工作区文件 ✓"""
    from ..lab.ledger import Ledger
    from ..lab.snapshots import (SnapshotStore, apply_plan,
                                 apply_run as apply_files)

    raw = dict(payload or {})
    root = str(raw.get('root') or default_root())
    version_id = str(raw.get('version_id') or raw.get('snapshot_id') or '')
    run_id = str(raw.get('run_id') or '')
    verification = None
    if version_id:
        store = SnapshotStore(root)
        record = store.get(version_id)
        if record is None:
            raise ValueError(f'找不到快照 {version_id}')
        source_type = 'snapshot'
        source_id = version_id
        try:
            verification = store.verify(version_id)
        except Exception:                                    # noqa: BLE001
            verification = {'ok': False, 'mismatches': []}
    elif run_id:
        item = Ledger(root).get(run_id)
        if item is None:
            raise ValueError(f'找不到实验 {run_id}')
        record = item.to_dict()
        source_type = 'run'
        source_id = run_id
    else:
        raise ValueError('apply_run 需要 run_id 或 version_id')
    workspace = str(raw.get('workspace')
                    or (Path(root) / 'applied' / source_id))
    write_flag = _flag_value(
        raw.get('write', raw.get('apply_files')), False)
    overwrite = _flag_value(raw.get('overwrite'), False)
    include_content = _flag_value(raw.get('include_content'), True)
    if write_flag:
        plan = apply_files(record, workspace, overwrite=overwrite,
                           include_content=include_content)
    else:
        plan = apply_plan(record, workspace,
                          include_content=include_content)
    result = {'ok': True, 'source_type': source_type,
              'source_id': source_id, **plan}
    if verification is not None:
        result['verification'] = _safe(verification)
        if not verification.get('ok'):
            result.setdefault('warnings', []).append(
                '快照校验未通过，源码/数据可能已变化')
    return result


def batch_experiments(payload: dict) -> dict:
    """批量为多个 spec 跑生成策略回测 ✓"""
    specs = payload.get('specs') or []
    if not isinstance(specs, list) or not specs:
        raise ValueError('batch 需要 specs 列表')
    if len(specs) > 30:
        raise ValueError('一次最多 30 组实验')
    results = []
    for number, spec in enumerate(specs):
        if not isinstance(spec, dict):
            continue
        try:
            result = strategy_backtest({
                'root': payload.get('root'), 'spec': spec})
            results.append({
                'index': number, 'name': spec.get('name') or '',
                'ok': True, 'root': result.get('root'),
                'metrics': result.get('metrics') or {},
            })
        except Exception as error:                           # noqa: BLE001
            results.append({'index': number,
                            'name': spec.get('name') or '',
                            'ok': False, 'error': repr(error)})
    return {'n': len(results), 'results': results}


def _kline_for_source(source: str):
    """优化端点：LocalDatas / TDX / CSV → KLine ✓"""
    import pandas as pd
    from ..indicators.core import KLine

    text = str(source)
    if os.path.isfile(text):
        try:
            from ..data.tdx import is_tdx_file, read_tdx
            if is_tdx_file(text):
                return KLine(read_tdx(text))
        except Exception:                                        # noqa: BLE001
            pass
        return KLine(pd.read_csv(text))
    try:
        from minibt import LocalDatas
        item = getattr(LocalDatas, text)
        return getattr(item, 'kline')
    except Exception as error:                                   # noqa: BLE001
        raise FileNotFoundError(f'优化端点找不到数据：{source}（{error}）') from error


def _apply_spec_settings(kline, spec, name: str = '') -> dict:
    """把生成策略的合约 / config 设置应用到 KLine ✓"""
    contract = (spec.contract_settings.get(str(name)) or {})
    for key in ('margin_rate', 'price_tick', 'volume_multiple',
                'fixed_commission', 'percent_commission', 'tick_commission'):
        value = contract.get(key)
        if value is None:
            continue
        try:
            setattr(kline, key, value)
        except Exception:                                    # noqa: BLE001
            pass
    config = spec.strategy_config or {}
    for key in ('margin_rate', 'slip_point', 'min_start_length'):
        value = config.get(key)
        if value is None:
            continue
        try:
            setattr(kline, key, value)
        except Exception:                                    # noqa: BLE001
            pass
    return contract


def _signal_kwargs(spec, name: str = '') -> dict:
    config = spec.strategy_config or {}
    contract = spec.contract_settings.get(str(name)) or {}
    out = {
        'init_cash': float(config.get('value') or 1_000_000.0),
        'slip_point': float(config.get('slip_point') or 0.0),
        'isplot': False, 'isreport': False,
    }
    if contract.get('fixed_commission') is not None:
        out['commission'] = float(contract['fixed_commission'])
        out['com_type'] = 1
    elif contract.get('percent_commission') is not None:
        out['commission'] = float(contract['percent_commission'])
        out['com_type'] = 2
    elif contract.get('tick_commission') is not None:
        out['commission'] = float(contract['tick_commission'])
        out['com_type'] = 0
    return out


def _optimize_ranges(config: dict) -> dict:
    """op_config 的 list 范围 → OptimizeConfig 的 tuple 范围 ✓"""
    output = {}
    for key, value in (config.get('params') or {}).items():
        if isinstance(value, (list, tuple)):
            nums = [float(item) for item in value
                    if isinstance(item, (int, float))]
            if len(nums) >= 2:
                low, high = min(nums), max(nums)
                diffs = [abs(nums[i + 1] - nums[i])
                         for i in range(len(nums) - 1) if nums[i + 1] != nums[i]]
                step = min(diffs) if diffs else max(1.0, high - low)
                if all(float(item).is_integer() for item in nums):
                    output[str(key)] = (int(low), int(high), max(1, int(step)))
                else:
                    output[str(key)] = (float(low), float(high), float(step))
                continue
        output[str(key)] = value
    return output


def _parse_param_values(value) -> list:
    """常量列表：支持 ``[1,2]`` / ``"1,2"`` / ``"'a','b'"`` ✓"""
    if isinstance(value, (list, tuple)):
        return list(value)
    text = str(value or '').strip()
    if not text:
        return []
    try:
        import ast
        parsed = ast.literal_eval(f'[{text}]')
        if isinstance(parsed, (list, tuple)):
            return list(parsed)
    except (ValueError, SyntaxError):
        pass
    return [part.strip().strip("'\"") for part in text.split(',') if part.strip()]


def _param_specs_to_ranges(specs: dict) -> dict:
    """前端「参数优化设置」→ ``OptimizeConfig.params`` ✓

    只返回勾选的参数；未勾选的参数保留指标 / 策略默认值。
    """
    ranges = {}
    for key, item in (specs or {}).items():
        if not isinstance(item, dict) or not item.get('enabled'):
            continue
        kind = str(item.get('kind') or 'int')
        if kind in ('int', 'float'):
            try:
                low = float(item.get('start'))
                high = float(item.get('end'))
                step = float(item.get('step'))
            except (TypeError, ValueError):
                raise ValueError(f'参数 {key} 的区间不完整') from None
            if high < low:
                low, high = high, low
            if step <= 0:
                step = 1.0 if kind == 'int' else (high - low) / 10 or 0.1
            if high == low:
                raise ValueError(f'参数 {key} 的起止不能相同')
            if kind == 'int':
                ranges[str(key)] = (int(round(low)), int(round(high)),
                                   max(1, int(round(step))))
            else:
                ranges[str(key)] = (float(low), float(high), float(step))
        elif kind in ('values', 'str', 'const', 'category', 'bool'):
            values = _parse_param_values(item.get('values'))
            if kind == 'bool' or (values and all(
                    isinstance(value, bool) for value in values)):
                # 布尔参数当常量优化：True / False ✓
                out = []
                for value in values or [True, False]:
                    if isinstance(value, bool):
                        text = 'True' if value else 'False'
                    else:
                        text = str(value).strip().strip("'\"")
                        text = 'True' if text.lower() in (
                            'true', '1', 'yes', 'on') else 'False'
                    if text not in out:
                        out.append(text)
                values = out or ['True', 'False']
            if len(values) < 2:
                raise ValueError(f'参数 {key} 至少需要两个候选值')
            ranges[str(key)] = values
        # 其它类型不参与优化：保留当前默认值
    return ranges


def param_specs_to_ranges(specs: dict) -> dict:
    return _param_specs_to_ranges(specs)


def _perf_matrix(indicator_cls, kline, frame, keys, limit: int = 30):
    """按 trials 参数逐组跑信号回测，拼 T×N 收益矩阵（PBO 用）✓"""
    if frame is None or frame.empty or not keys:
        return None
    columns = {}
    for number, (_, row) in enumerate(frame.head(limit).iterrows()):
        params = {}
        for key in keys:
            if key not in row or pd.isna(row[key]):
                continue
            value = row[key]
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            params[str(key)] = value
        try:
            indicator = indicator_cls(kline, **params)
            result = indicator.signal_backtest(
                size=1, isplot=False, isreport=False)
            profits = getattr(result, 'profits', None)
            if profits is None or len(profits) < 3:
                continue
            values = pd.Series(profits).astype(float).pct_change().dropna()
            if not values.empty:
                columns[f'trial_{number}'] = values
        except Exception:                                        # noqa: BLE001
            continue
    if len(columns) < 2:
        return None
    return pd.concat(columns.values(), axis=1).sort_index()


def strategy_optimize(payload: dict) -> dict:
    """信号参数优化：GeneratedFactorIndicator + signal_backtest ✓"""
    from ..lab.strategy_gen import StrategySpec, write_strategy
    from ..lab import expr as lab_expr
    from .research import run_strategy_slice

    raw = dict(payload.get('spec') or payload or {})
    factors = raw.get('factors') or []
    if len(factors) > 1 and not raw.get('signal_file'):
        combined = factor_combine({
            'data': {'paths': raw.get('instruments') or {}},
            'factors': factors, 'horizon': raw.get('horizon') or 1,
            'method': raw.get('factor_method') or 'icir',
            'train_ratio': raw.get('factor_train_ratio') or 0.6,
            'n_groups': raw.get('n_groups') or 5,
        })
        raw['signal_file'] = combined.get('signal_file') or ''
    spec = StrategySpec(raw)
    digest = hashlib.sha1(json.dumps(raw, sort_keys=True, default=str)
                          .encode('utf-8')).hexdigest()[:10]
    spec.name = _safe_class_name(raw.get('name')
                                 or f'Generated_{digest}')
    root = _strategy_dir(payload, spec, raw)
    path = write_strategy(str(root), spec)
    import importlib.util
    from .. import OptimizeConfig

    multi_contract = len(spec.names) > 1

    try:
        lab_expr.register_catalog(only=(
            'rsi', 'sma', 'ema', 'atr', 'macd', 'bbands', 'cci', 'adx',
            'obv', 'mfi', 'roc', 'stoch', 'willr'))
    except Exception:                                            # noqa: BLE001
        pass
    module_spec = importlib.util.spec_from_file_location(
        f'lab_opt_{digest}', path)
    if module_spec is None or module_spec.loader is None:
        raise ValueError('无法加载生成的策略文件')
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    indicator_cls = getattr(module, f'{spec.name}Indicator', None)
    if indicator_cls is None:
        raise ValueError('生成策略里没有 Indicator 类，无法做信号优化')
    kline = _kline_for_source(spec.sources[0])
    _apply_spec_settings(kline, spec, spec.names[0])
    indicator = indicator_cls(kline)
    op_config = spec.op_config()
    params = _optimize_ranges(op_config)
    if payload.get('param_specs') is not None:
        params = _param_specs_to_ranges(payload.get('param_specs') or {})
        if not params:
            raise ValueError('参数优化设置里至少勾选一个参数')
    elif payload.get('params'):
        params = _optimize_ranges({'params': payload['params']})
    method = str(payload.get('method') or op_config.get('method')
                 or 'grid')
    if method not in ('grid', 'optuna'):
        method = 'grid'
    weights = op_config.get('weights')
    if isinstance(weights, list):
        weights = tuple(weights)
    opt_options = dict(op_config.get('config')
                       or op_config.get('opconfig') or {})
    try:
        from .lab_jobs import progress_callback
        callback = progress_callback(int(opt_options.get('n_trials') or 100))
        if callback is not None:
            callbacks = list(opt_options.get('callbacks') or [])
            callbacks.append(callback)
            opt_options['callbacks'] = callbacks
    except Exception:                                        # noqa: BLE001
        pass
    config = OptimizeConfig(
        params=params,
        target=payload.get('target') or op_config.get('target') or 'sharpe',
        method=method,
        weights=weights,
        config=opt_options,
        n_jobs=int(payload.get('n_jobs')
                   or op_config.get('n_jobs') or 1),
    )
    if multi_contract:
        # 多合约：逐腿信号回测 + 联合打分（组合收益均值）→ 完整 Strategy 复核
        from itertools import product
        import contextlib
        import io

        frames = {}
        leg_klines = []
        for name, source in spec.instruments.items():
            try:
                frame = load_frame(source)
            except Exception:                                    # noqa: BLE001
                frame = None
            if frame is None or frame.empty:
                continue
            frames[str(name)] = frame
            frames.setdefault(str(source), frame)
            try:
                leg_kline = _kline_for_source(source)
                _apply_spec_settings(leg_kline, spec, name)
                leg_klines.append((str(name), leg_kline))
            except Exception:                                    # noqa: BLE001
                continue

        def _values(value):
            if isinstance(value, (list, tuple)) and len(value) >= 2:
                nums = [float(item) for item in value]
                if len(nums) == 2:
                    nums = [nums[0], nums[1], 1.0]
                low, high = min(nums[0], nums[-1]), max(nums[0], nums[-1])
                step = abs(nums[1] - nums[0]) or max(1.0, high - low)
                out = []
                current = low
                while current <= high + 1e-9 and len(out) < 50:
                    out.append(int(current) if float(current).is_integer()
                               else round(current, 8))
                    current += step
                return out or [value]
            return [value]

        keys = list(params)
        combinations = list(product(*(_values(params[key]) for key in keys)))
        combinations = combinations[:30]
        rows = []
        matrix = {}
        for number, combo in enumerate(combinations):
            values = dict(zip(keys, combo))
            leg_returns = []
            for _name, leg_kline in leg_klines:
                try:
                    leg = indicator_cls(leg_kline, **values)
                    with contextlib.redirect_stdout(io.StringIO()):
                        result = leg.signal_backtest(
                            size=1, **_signal_kwargs(spec, _name))
                    profits = getattr(result, 'profits', None)
                    if profits is None or len(profits) < 3:
                        continue
                    leg_returns.append(
                        pd.Series(profits).astype(float).pct_change().dropna())
                except Exception:                                # noqa: BLE001
                    continue
            if not leg_returns:
                continue
            combined = pd.concat(leg_returns, axis=1).mean(axis=1).dropna()
            if len(combined) < 3:
                continue
            score = float(combined.mean() / combined.std(ddof=1)
                          * np.sqrt(252)) if combined.std(ddof=1) else 0.0
            rows.append({**values, 'sharpe': score})
            matrix[f'trial_{number}'] = combined
        if not rows:
            raise ValueError('多合约逐腿信号优化没有产出结果')
        best = max(rows, key=lambda item: item.get('sharpe', float('-inf')))
        best_params = {key: best[key] for key in keys}
        full = run_strategy_slice(path, frames, params=best_params,
                                  with_returns=True)
        item = (full.get('strategies') or [{}])[0]
        root.mkdir(parents=True, exist_ok=True)
        opt_dir = root / 'optimize'
        opt_dir.mkdir(parents=True, exist_ok=True)
        trials = pd.DataFrame(rows)
        trials_file = opt_dir / 'trials.csv'
        trials.to_csv(trials_file, index=False, encoding='utf-8-sig')
        perf_file = ''
        if matrix:
            perf = pd.concat(matrix.values(), axis=1).sort_index()
            perf_file = str(opt_dir / 'perf_matrix.csv')
            perf.to_csv(perf_file, encoding='utf-8-sig')
        (opt_dir / 'best_params.json').write_text(json.dumps({
            'best_params': _safe(best_params),
            'best_score': _safe(best.get('sharpe')),
            'n_trials': len(rows),
        }, ensure_ascii=False, indent=2), encoding='utf-8')
        (root / 'backtest.json').write_text(
            json.dumps(_safe(item), ensure_ascii=False, indent=2),
            encoding='utf-8')
        return {
            'mode': 'multi_joint_signal_verify',
            'path': path,
            'root': str(root),
            'spec': raw,
            'params': _safe(best_params),
            'best_score': _safe(best.get('sharpe')),
            'n_trials': len(rows),
            'full_metrics': _safe(item.get('metrics') or {}),
            'trials': _safe(trials.head(200)),
            'trials_file': str(trials_file),
            'perf_file': perf_file,
            'best_file': str(opt_dir / 'best_params.json'),
        }

    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        result = indicator.signal_backtest(
            size=1, optimize=config, **_signal_kwargs(spec, spec.names[0]))
    root.mkdir(parents=True, exist_ok=True)
    opt_dir = root / 'optimize'
    opt_dir.mkdir(parents=True, exist_ok=True)
    frame = result.to_dataframe() if hasattr(result, 'to_dataframe') else None
    trials_file = opt_dir / 'trials.csv'
    if frame is not None:
        frame.to_csv(trials_file, index=False, encoding='utf-8-sig')
    (opt_dir / 'best_params.json').write_text(json.dumps({
        'best_params': _safe(result.best_params),
        'best_score': _safe(result.best_score),
        'target': _safe(result.target),
        'method': _safe(result.method),
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    perf_file = ''
    n_perf = 0
    if payload.get('perf_matrix'):
        try:
            key_names = list((config.params or {}).keys())
            matrix = _perf_matrix(indicator_cls, kline, frame, key_names)
            if matrix is not None:
                perf_path = opt_dir / 'perf_matrix.csv'
                matrix.to_csv(perf_path, encoding='utf-8-sig')
                perf_file = str(perf_path)
                n_perf = int(matrix.shape[1])
        except Exception:                                        # noqa: BLE001
            perf_file = ''
    return {
        'path': path,
        'root': str(root),
        'spec': raw,
        'perf_file': perf_file,
        'n_perf': n_perf,
        'params': _safe(result.best_params),
        'best_score': _safe(result.best_score),
        'target': _safe(result.target),
        'method': _safe(result.method),
        'n_trials': int(len(frame)) if frame is not None else 0,
        'trials': _safe(frame.head(200)) if frame is not None else [],
        'trials_file': str(trials_file),
        'best_file': str(opt_dir / 'best_params.json'),
    }


def summary_chart(payload: dict) -> dict:
    """累计收益汇总图：合约 × 因子 × 分组（默认 5 组）✓"""
    from ..lab import expr as lab_expr
    from ..lab import report as lab_report

    source = payload.get('data')
    if not source:
        raise ValueError('summary 需要 data')
    panel = _load_panel(source)
    try:
        lab_expr.register_catalog(only=(
            'rsi', 'sma', 'ema', 'atr', 'macd', 'bbands', 'cci', 'adx',
            'obv', 'mfi', 'roc', 'stoch', 'willr'))
    except Exception:                                            # noqa: BLE001
        pass
    specs = payload.get('factors') or []
    if not specs:
        expression = str(payload.get('factor')
                         or 'CSRank(Ref($close, 20) / $close - 1)')
        specs = [{'kind': 'expression', 'name': expression,
                  'expression': expression}]
    horizons = _horizon_values(payload)
    horizon = horizons[0]
    price = str(payload.get('price') or 'close')
    n_groups = int(payload.get('n_groups') or 5)
    theme = str(payload.get('theme') or 'dark')
    curves: dict[str, pd.Series] = {}
    factor_keys = []
    for spec in specs:
        wide, name, key = _analysis_factor(panel, spec)
        factor_keys.append(key)
        curves.update(_summary_curves(panel, wide, name, price, horizon,
                                      n_groups))
    if not curves:
        raise ValueError('汇总累计收益没有可画的曲线')
    total_curves = len(curves)
    top_n = max(0, int(payload.get('top_n') or 0))
    if top_n:
        def final_value(item):
            values = item[1]
            try:
                return float(values.dropna().iloc[-1])
            except (IndexError, TypeError, ValueError):
                return float('-inf')
        curves = dict(sorted(curves.items(), key=final_value,
                             reverse=True)[:top_n])
    key = hashlib.sha1(json.dumps({
        'data': source, 'factors': factor_keys, 'price': price,
        'horizon': horizon, 'n_groups': n_groups, 'theme': theme,
        'top_n': top_n, 'v': CHART_STYLE_VERSION,
    }, sort_keys=True, default=str).encode('utf-8')).hexdigest()[:12]
    directory = _charts_root() / key
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / 'summary.html'
    if not path.is_file() or payload.get('refresh'):
        chart = lab_report.cumulative_curves(
            curves, width=1600, height=360, theme=theme,
            title=f'Cumulative Return · h={horizon}')
        chart.save_html(str(path))
    actual_groups = sorted({
        int(match.group(1))
        for name in curves
        if (match := re.search(r'Group(\d+)$', str(name)))
    })
    return {
        'key': key,
        'file': str(path),
        'url': f'/lab_chart?key={key}&chart=summary',
        'n_curves': len(curves),
        'actual_groups': actual_groups,
        'n_groups': n_groups,
        'total_curves': total_curves,
        'top_n': top_n,
        'horizon': horizon,
        'price': price,
        'n_groups': n_groups,
        'curves': list(curves)[:200],
    }


def analyze(payload: dict) -> dict:
    """合并因子分析：多合约 × 多因子 × 多持有期 → 报告 + 图表组 ✓"""
    from ..lab import expr as lab_expr
    from ..lab.panel_factor import evaluate_panel_factor

    source = payload.get('data')
    if not source:
        raise ValueError('analyze 需要 data（{"paths": ...} / {"path": ...}）')
    panel = _load_panel(source)
    try:
        lab_expr.register_catalog(only=(
            'rsi', 'sma', 'ema', 'atr', 'macd', 'bbands', 'cci', 'adx',
            'obv', 'mfi', 'roc', 'stoch', 'willr'))
    except Exception:                                            # noqa: BLE001
        pass

    specs = payload.get('factors') or []
    if not specs:
        expression = str(payload.get('factor')
                         or 'CSRank(Ref($close, 20) / $close - 1)')
        specs = [{'kind': 'expression', 'name': expression,
                  'expression': expression}]
    price = str(payload.get('price') or 'close')
    horizons = _horizon_values(payload)
    theme = str(payload.get('theme') or 'dark')
    common = {
        'data': source, 'price': price, 'theme': theme,
        'n_groups': int(payload.get('n_groups') or 5),
        'lag': int(payload.get('lag') or 0),
        'ic_window': int(payload.get('ic_window') or 60),
        'refresh': bool(payload.get('refresh')),
    }

    factors = []
    for spec in specs:
        wide, name, key = _analysis_factor(panel, spec)
        factors.append({'spec': spec, 'wide': wide, 'name': name, 'key': key})

    # 多因子相关性：价格列（如果给了）+ 因子值 ✓
    corr_cols: dict[str, pd.Series] = {}
    field = price if price in panel.fields else 'close'
    if field in panel.fields:
        # 多合约时价格取截面均值，单合约就是该列 ✓
        corr_cols[field] = panel[field].mean(axis=1)
    for factor in factors:
        corr_cols[factor['name']] = factor['wide'].mean(axis=1)
    corr = _correlation_payload(
        pd.DataFrame(corr_cols), threshold=float(payload.get('threshold') or 0.8),
        method=str(payload.get('method') or 'spearman'))

    reports = []
    groups = []
    for factor in factors:
        for horizon in horizons:
            label = _price_label(panel, price, horizon)
            report = evaluate_panel_factor(
                factor['wide'], panel=panel, label=label,
                horizon=horizon,
                n_groups=int(payload.get('n_groups') or 5),
                lag=int(payload.get('lag') or 0),
                ic_window=int(payload.get('ic_window') or 60),
                name=factor['name'])
            reports.append({
                'name': factor['name'],
                'horizon': horizon,
                'mode': report.mode,
                'summary': _panel_summary(report),
                'meta': _safe(report.meta),
                'layered': _safe(report.layered),
            })
            child = dict(common)
            child['horizon'] = horizon
            child['_panel'] = panel
            child['_report'] = report
            if str(factor['spec'].get('kind') or '') == 'expression':
                child['factor'] = str(factor['spec'].get('expression')
                                      or factor['spec'].get('expr') or '')
            else:
                child['factors'] = [factor['spec']]
            chart_result = charts(child)
            # ★ 必须放在 `**chart_result` 之后：charts 自己也返回 `factor`
            #   （表达式 / 指标 key），先写会被覆盖 → 前端筛选按报告名匹配
            #   不到，最后一张图都不显示 ✗
            groups.append({
                **chart_result,
                'factor': factor['name'],
                'horizon': horizon,
                'note': chart_result.get('empty_reason') or '',
            })

    return {
        'mode': 'analysis',
        'data': source,
        'price': price,
        'contracts': panel.instruments,
        'horizons': horizons,
        'factors': reports,
        'correlation': corr,
        'charts': groups,
    }


def charts(payload: dict) -> dict:
    """生成面板因子图表（HTML 文件；desk iframe 直接装载 ✓）

    ``horizons`` 给多组持有期时，逐组生成图表并返回
    ``{'mode': 'multi-horizon', 'horizons': [...], 'groups': [...]}`` ✓
    """
    horizons = payload.get('horizons')
    if horizons:
        if isinstance(horizons, str):
            horizons = horizons.replace('，', ',').split(',')
        values = []
        for item in horizons:
            try:
                value = int(float(item))
            except (TypeError, ValueError):
                continue
            if value > 0 and value not in values:
                values.append(value)
        if len(values) > 1:
            groups = []
            for value in values:
                child = dict(payload)
                child.pop('horizons', None)
                child['horizon'] = value
                result = charts(child)
                groups.append({'horizon': value, **result})
            return {'mode': 'multi-horizon', 'horizons': values,
                    'groups': groups}
        if values:
            payload = dict(payload)
            payload.pop('horizons', None)
            payload['horizon'] = values[0]

    from ..lab import expr as lab_expr
    from ..lab import report as lab_report
    from ..lab.panel_factor import evaluate_panel_factor

    source = payload.get('data')
    if not source:
        raise ValueError('charts 需要 data（{"paths": ...} / {"path": ...}）')
    panel = payload.get('_panel') or _load_panel(source)

    # 常用指标（RSI / ATR / MACD …）按需注册，表达式里能直接用 ✓
    try:
        lab_expr.register_catalog(only=(
            'rsi', 'sma', 'ema', 'atr', 'macd', 'bbands', 'cci', 'adx',
            'obv', 'mfi', 'roc', 'stoch', 'willr'))
    except Exception:                                            # noqa: BLE001
        pass
    expression = str(payload.get('factor') or 'CSRank(Ref($close, 20) / $close - 1)')
    factor_specs = payload.get('factors') or []
    if factor_specs:
        factor = _panel_indicator_factor(panel, factor_specs[0])
        expression = 'indicator:' + json.dumps(factor_specs[0],
                                                sort_keys=True, default=str)
    else:
        factor = lab_expr.Expression(expression).evaluate(panel)
    horizon_value = int(payload.get('horizon') or 1)
    price = payload.get('price')
    label = _price_label(panel, price, horizon_value) if price else None
    report = payload.get('_report')
    if report is None:
        report = evaluate_panel_factor(
            factor, panel=panel, label=label,
            horizon=horizon_value,
            n_groups=int(payload.get('n_groups') or 5),
            lag=int(payload.get('lag') or 0),
            ic_window=int(payload.get('ic_window') or 60),
            name=str(payload.get('name') or 'factor'))

    theme = str(payload.get('theme') or 'dark')
    key = hashlib.sha1(json.dumps({
        'data': source, 'factor': expression, 'theme': theme,
        'price': price,
        'horizon': payload.get('horizon'), 'n_groups': payload.get('n_groups'),
        'lag': payload.get('lag'), 'ic_window': payload.get('ic_window'),
        'v': CHART_STYLE_VERSION,
    }, sort_keys=True, default=str).encode('utf-8')).hexdigest()[:12]
    directory = _charts_root() / key
    items = []
    if directory.is_dir() and not payload.get('refresh'):
        for name in CHART_TITLES:
            path = directory / f'{name}.html'
            if path.is_file():
                items.append({'key': name, 'title': CHART_TITLES[name],
                              'file': str(path)})
    if not items:
        paths = lab_report.save_charts(report, directory, theme=theme)
        for name, path in paths.items():
            items.append({'key': name, 'title': CHART_TITLES.get(name, name),
                          'file': path})
    for item in items:
        item['url'] = f'/lab_chart?key={key}&chart={item["key"]}'
    return {
        'key': key, 'dir': str(directory), 'factor': expression,
        'summary': _safe(report.summary), 'mode': report.mode,
        'charts': items,
        # 因子可能是常数 / 样本太少 → 没有可画图；把原因带回前端提示 ✓
        'empty_reason': ('' if items else
                         '该因子没有可绘制的图表：IC / 月度 IC / Q-Q 样本不足'
                         '（例如因子值全为常数或波动为零）'),
    }


def chart_html(key: str, chart: str) -> str:
    """读回一张图的 HTML（desk `/lab_chart` 路由用；校验 key / chart ✓）"""
    key = str(key or '')
    chart = str(chart or '')
    if not re.fullmatch(r'[0-9a-f]{12}', key):
        raise ValueError('非法的图表 key')
    if chart not in ('portfolio', 'summary') and chart not in CHART_TITLES:
        raise ValueError('非法的图表名')
    path = _charts_root() / key / f'{chart}.html'
    if not path.is_file():
        path = _portfolio_root() / key / f'{chart}.html'
    if not path.is_file():
        raise FileNotFoundError(f'图表还没有生成：{chart}')
    return path.read_text(encoding='utf-8')


# ---------------------------------------------------------------------------
# 8) 组合回测（TopkDropout → 指标 / 图 7 / 台账）
# ---------------------------------------------------------------------------
def _float(payload: dict, name: str, default: float) -> float:
    try:
        value = float(payload.get(name))
    except (TypeError, ValueError):
        return float(default)
    return value


def _int(payload: dict, name: str, default: int) -> int:
    try:
        return int(payload.get(name))
    except (TypeError, ValueError):
        return int(default)


def verdict(payload: dict) -> dict:
    """把回测 / 过拟合 / 扫描 / WF 合成一个可执行结论 ✓

    不重新跑任何模型，只做门槛判定；缺失项标为 pending，
    避免“只跑回测就显示可上实盘”。
    """
    limits = {
        'trades': 30,
        'sharpe': 0.8,
        'drawdown': -0.25,
        'dsr': 0.95,
        'pbo': 0.10,
        'scan_ratio': 0.5,
        'wf_sharpe': 0.5,
        'wf_windows': 3,
        'wf_positive': 0.5,
        'portfolio_return': 0.0,
        'portfolio_drawdown': -0.25,
        'turnover': 1.0,
        'max_weight': 0.5,
    }
    limits.update({
        str(key): float(value)
        for key, value in (payload.get('thresholds') or {}).items()
    })

    backtest = payload.get('backtest') or {}
    if isinstance(backtest, dict) and isinstance(backtest.get('metrics'), dict):
        backtest = backtest['metrics']
    overfit = payload.get('overfit') or {}
    scan = payload.get('scan') or {}
    walk = payload.get('walkforward') or {}
    portfolio = payload.get('portfolio') or {}
    if isinstance(portfolio, dict) and isinstance(
            portfolio.get('metrics'), dict):
        portfolio = portfolio['metrics']
    dsr = overfit.get('dsr') or {}
    pbo = overfit.get('pbo') or {}
    plateau = scan.get('plateau') or {}
    wf = walk.get('summary') or {}

    checks: list[dict] = []

    def add(key: str, label: str, value, passed, note: str,
            display: str | None = None) -> None:
        actual = None
        if isinstance(value, (int, float)) and np.isfinite(value):
            actual = float(value)
        checks.append({
            'key': key,
            'label': label,
            'actual': actual,
            'display': display if display is not None else (
                '—' if actual is None else f'{actual:.4g}'),
            'passed': None if actual is None else bool(passed),
            'note': note,
        })

    # 回测基础（有回测才有意义）
    if backtest:
        add('trades', '交易笔数', backtest.get('trades'),
            float(backtest.get('trades') or 0) >= limits['trades'],
            f'≥ {limits["trades"]:g} 笔')
        add('sharpe', '回测夏普', backtest.get('sharpe'),
            float(backtest.get('sharpe') or 0) >= limits['sharpe'],
            f'≥ {limits["sharpe"]:g}')
        add('drawdown', '最大回撤', backtest.get('drawdown'),
            float(backtest.get('drawdown') or 0) >= limits['drawdown'],
            f'≥ {limits["drawdown"]:g}')

    if dsr:
        add('dsr', 'DSR 显著性', dsr.get('dsr'),
            float(dsr.get('dsr') or 0) >= limits['dsr'],
            f'≥ {limits["dsr"]:g}')
    else:
        add('dsr', 'DSR 显著性', None, None, '先跑过拟合')
    if pbo:
        add('pbo', 'PBO 过拟合概率', pbo.get('pbo'),
            float(pbo.get('pbo') or 0) <= limits['pbo'],
            f'≤ {limits["pbo"]:g}')
    else:
        add('pbo', 'PBO 过拟合概率', None, None, '需要收益率矩阵')

    if plateau:
        ratio = plateau.get('ratio')
        passed = (str(plateau.get('verdict') or '') == 'plateau'
                  or (isinstance(ratio, (int, float))
                      and float(ratio) >= limits['scan_ratio']))
        add('scan', '参数平原', ratio, passed,
            f'邻居比 ≥ {limits["scan_ratio"]:g}',
            display=str(plateau.get('verdict') or '—'))
    else:
        add('scan', '参数平原', None, None, '先跑参数扫描')

    if wf:
        add('wf_sharpe', 'WF 样本外夏普', wf.get('sharpe'),
            float(wf.get('sharpe') or 0) >= limits['wf_sharpe'],
            f'≥ {limits["wf_sharpe"]:g}')
        add('wf_windows', 'WF 窗口数', wf.get('n_windows'),
            float(wf.get('n_windows') or 0) >= limits['wf_windows'],
            f'≥ {limits["wf_windows"]:g}')
        add('wf_positive', 'WF 正收益窗口',
            wf.get('positive_window_ratio'),
            float(wf.get('positive_window_ratio') or 0)
            >= limits['wf_positive'],
            f'≥ {limits["wf_positive"]:g}')
    else:
        for key, label in (('wf_sharpe', 'WF 样本外夏普'),
                           ('wf_windows', 'WF 窗口数'),
                           ('wf_positive', 'WF 正收益窗口')):
            add(key, label, None, None, '先跑 Walk-forward')

    lookahead = payload.get('lookahead')
    if isinstance(lookahead, dict):
        state = str(lookahead.get('status') or '')
        passed_flag = (True if state == 'clean' else
                       False if state == 'mismatch' else None)
        add('lookahead', '未来函数检查',
            1 if passed_flag is not None else None,
            bool(passed_flag),
            '先跑未来函数检查' if not state else f'status={state}',
            display=state or '—')

    if portfolio:
        add('portfolio_return', '组合净收益', portfolio.get('net_return'),
            float(portfolio.get('net_return') or 0)
            >= limits['portfolio_return'],
            f'≥ {limits["portfolio_return"]:g}')
        add('portfolio_drawdown', '组合最大回撤',
            portfolio.get('max_drawdown'),
            float(portfolio.get('max_drawdown') or 0)
            >= limits['portfolio_drawdown'],
            f'≥ {limits["portfolio_drawdown"]:g}')
        add('turnover', '平均换手', portfolio.get('turnover_mean'),
            float(portfolio.get('turnover_mean') or 0)
            <= limits['turnover'],
            f'≤ {limits["turnover"]:g}')
        add('max_weight', '最大单标权重', portfolio.get('max_weight'),
            float(portfolio.get('max_weight') or 0)
            <= limits['max_weight'],
            f'≤ {limits["max_weight"]:g}')

    n_checks = len(checks)
    n_passed = sum(1 for item in checks if item['passed'] is True)
    n_missing = sum(1 for item in checks if item['passed'] is None)
    if n_checks == 0 or n_missing:
        state = 'pending'
        label = '待补齐下游检验' if n_checks else '还没有结果'
        next_step = '先完成过拟合 / 参数扫描 / WF' if n_checks else '先跑回测'
    elif n_passed == n_checks:
        state = 'pass'
        label = '可进入模拟盘'
        next_step = '用同一参数跑模拟盘，再核对信号一致率'
    elif n_passed >= max(1, int(n_checks * 2 / 3)):
        state = 'watch'
        label = '观察 / 补强'
        next_step = '失败项优先补样本外，不要直接上实盘'
    else:
        state = 'fail'
        label = '不建议继续'
        next_step = '先回到因子 / 策略假设，别调参硬凑'
    return {
        'verdict': state,
        'label': label,
        'next': next_step,
        'n_checks': n_checks,
        'n_passed': n_passed,
        'n_missing': n_missing,
        'checks': checks,
        'thresholds': limits,
    }


def optimize_options(payload: dict) -> dict:
    """优化器弹窗用：OPTTargetType / sampler / pruner 候选 ✓"""
    from .research import TARGET_METRICS
    samplers = [
        'BaseSampler', 'GridSampler', 'RandomSampler', 'TPESampler',
        'CmaEsSampler', 'PartialFixedSampler', 'NSGAIISampler',
        'NSGAIIISampler', 'MOTPESampler', 'QMCSampler',
        'BruteForceSampler', 'IntersectionSearchSpace',
        'intersection_search_space',
    ]
    pruners = [
        'BasePruner', 'MedianPruner', 'NopPruner', 'PatientPruner',
        'PercentilePruner', 'SuccessiveHalvingPruner', 'HyperbandPruner',
        'ThresholdPruner',
    ]
    return {
        'targets': list(TARGET_METRICS),
        'samplers': samplers,
        'pruners': pruners,
        'defaults': {
            'target': 'sharpe',
            'method': 'optuna',
            'weights': 1,
            'n_trials': 100,
            'sampler': 'NSGAIISampler',
            'pruner': 'HyperbandPruner',
        },
    }


def allocation_run(payload: dict) -> dict:
    """多策略收益 → 组合净值（15 种方法 + 约束 + 成本 + 快照）✓"""
    from ..lab import report as lab_report
    from ..lab.allocation import (allocate, method_catalog,
                                  normalize_method)
    from ..lab.ledger import Ledger
    from ..lab.snapshots import SnapshotStore

    root = str(payload.get('root') or default_root())
    entries = payload.get('returns') or payload.get('paths') or {}
    if isinstance(entries, dict):
        items = [(str(name), str(path)) for name, path in entries.items()]
    elif isinstance(entries, (list, tuple)):
        items = []
        for item in entries:
            if isinstance(item, dict):
                items.append((str(item.get('name') or ''),
                              str(item.get('path') or '')))
            else:
                items.append(('', str(item)))
    else:
        items = []
    budgets_param = payload.get('budgets')
    if payload.get('run_ids'):
        store = Ledger(root)
        items = []
        run_id_list = list(payload.get('run_ids') or [])
        budget_map = {}
        budget_list = (list(budgets_param)
                       if isinstance(budgets_param, (list, tuple))
                       and len(budgets_param) == len(run_id_list) else None)
        used_names = set()
        for number, run_id in enumerate(run_id_list):
            record = store.get(str(run_id))
            if record is None:
                continue
            candidate = ''
            for artifact in record.artifacts:
                text = str(artifact)
                if text.endswith(('returns.csv', 'report_normal.csv')):
                    candidate = text
                    break
            if candidate:
                base = str(record.strategy or record.run_id)
                name = base
                suffix = 2
                while name in used_names:
                    name = f'{base}#{suffix}'
                    suffix += 1
                used_names.add(name)
                items.append((name, candidate))
                if budget_list is not None:
                    budget_map[name] = budget_list[number]
        if budget_list is not None:
            budgets_param = budget_map
    snapshot_raw = payload.get('snapshot_ids') or payload.get('version_ids')
    snapshot_pairs: list[tuple[str, str]] = []
    if isinstance(snapshot_raw, dict):
        snapshot_pairs = [(str(name), str(version_id))
                          for name, version_id in snapshot_raw.items()]
    elif isinstance(snapshot_raw, (list, tuple)):
        for item in snapshot_raw:
            if isinstance(item, dict):
                version_id = str(item.get('version_id') or
                                 item.get('snapshot_id') or
                                 item.get('id') or '')
                snapshot_pairs.append((str(item.get('name') or ''), version_id))
            else:
                snapshot_pairs.append(('', str(item)))
    elif snapshot_raw:
        snapshot_pairs = [('', str(snapshot_raw))]
    snapshot_pairs = [(name, version_id) for name, version_id in snapshot_pairs
                      if version_id]
    if len(items) + len(snapshot_pairs) < 2:
        raise ValueError('多策略分配至少需要 2 条收益序列')
    series = {}
    for number, (name, path) in enumerate(items):
        frame = load_frame(path)
        if frame.empty:
            continue
        columns = [column for column in ('returns', 'net', 'return')
                   if column in frame.columns]
        if not columns:
            numeric = list(frame.select_dtypes(include='number').columns)
            if not numeric:
                continue
            column = numeric[0]
        else:
            column = columns[0]
        values = frame[column].astype(float)
        if column == 'return' and 'cost' in frame.columns:
            values = values - frame['cost'].fillna(0.0)
        series[name or f'strategy_{number}'] = values
    snapshot_store = SnapshotStore(root) if snapshot_pairs else None
    for number, (name, version_id) in enumerate(snapshot_pairs):
        values = _snapshot_returns(root, version_id)
        record = snapshot_store.get(version_id) if snapshot_store else None
        label = (name or str((record or {}).get('name') or version_id) or
                 f'snapshot_{number}')
        key_name = label
        suffix = 2
        while key_name in series:
            key_name = f'{label}#{suffix}'
            suffix += 1
        series[key_name] = values
    if len(series) < 2:
        raise ValueError('有效收益序列少于 2 条')
    returns = pd.concat(series, axis=1).sort_index().fillna(0.0)
    method = normalize_method(str(payload.get('method') or 'equal'))
    window = int(payload.get('window') or 60)
    rebalance = int(payload.get('rebalance') or 1)
    cost = float(payload.get('cost') or 0.0)
    periods_value = (int(payload.get('periods') or 0)
                     or infer_periods(returns.index))
    min_weight = payload.get('min_weight', payload.get('asset_min'))
    max_weight = payload.get('max_weight', payload.get('asset_max'))
    turnover_limit = payload.get('turnover_limit',
                                 payload.get('max_turnover'))
    risk_aversion = float(payload.get('risk_aversion') or 2.0)
    rf = float(payload.get('rf') or 0.0)
    allow_short = bool(payload.get('allow_short'))
    custom_file = str(payload.get('custom_file')
                      or payload.get('allocation_file') or '')
    custom_params = (payload.get('custom_params')
                     if isinstance(payload.get('custom_params'), dict) else {})
    n_clusters = payload.get('n_clusters')
    benchmark = payload.get('benchmark')
    if isinstance(benchmark, (list, tuple)):
        values = [float(item) for item in benchmark]
        if len(values) == len(returns):
            benchmark = pd.Series(values, index=returns.index)
        else:
            raise ValueError('benchmark 序列长度与收益不一致')
    benchmark_weights = payload.get('benchmark_weights')
    result = allocate(
        returns, method=method, window=window, rebalance=rebalance,
        cost=cost, budgets=budgets_param,
        periods=periods_value, min_weight=min_weight,
        max_weight=max_weight, turnover_limit=turnover_limit,
        risk_aversion=risk_aversion, rf=rf, benchmark=benchmark,
        benchmark_weights=benchmark_weights, allow_short=allow_short,
        custom_file=custom_file, custom_params=custom_params,
        n_clusters=n_clusters,
    )
    theme = str(payload.get('theme') or 'dark')
    key_payload = {
        'items': items,
        'snapshot_ids': [version_id for _name, version_id in snapshot_pairs],
        'method': method, 'window': window, 'rebalance': rebalance,
        'cost': cost, 'periods': periods_value,
        'min_weight': min_weight, 'max_weight': max_weight,
        'turnover_limit': turnover_limit, 'risk_aversion': risk_aversion,
        'rf': rf, 'allow_short': allow_short, 'n_clusters': n_clusters,
        'custom_file': custom_file, 'custom_params': custom_params,
        'benchmark': (benchmark if isinstance(benchmark, str) else
                      (benchmark.tolist() if hasattr(benchmark, 'tolist')
                       else benchmark)),
        'benchmark_weights': benchmark_weights,
        'budgets': budgets_param,
    }
    key = hashlib.sha1(json.dumps(
        key_payload, sort_keys=True, default=str,
    ).encode('utf-8')).hexdigest()[:12]
    folder = _charts_root() / f'alloc_{key}'
    folder.mkdir(parents=True, exist_ok=True)
    chart = folder / 'allocation.html'
    lab_report.portfolio_report(result.report_normal(), theme=theme).save_html(
        str(chart))
    saved_paths = result.save(folder)
    ledger_id = ''
    params_record = {
        'method': method, 'window': window, 'rebalance': rebalance,
        'cost': cost, 'periods': periods_value,
        'min_weight': min_weight, 'max_weight': max_weight,
        'turnover_limit': turnover_limit, 'risk_aversion': risk_aversion,
        'rf': rf, 'allow_short': allow_short, 'n_clusters': n_clusters,
        'custom_file': custom_file, 'custom_params': custom_params,
        'benchmark': (benchmark if isinstance(benchmark, str) else
                      (benchmark.tolist() if hasattr(benchmark, 'tolist')
                       else benchmark)),
        'benchmark_weights': benchmark_weights,
        'budgets': budgets_param,
    }
    try:
        record = Ledger(root).record(
            'backtest', strategy='allocation', params=params_record,
            metrics=result.metrics,
            artifacts=[str(chart)] + list(saved_paths),
            tags=['allocation'])
        ledger_id = record.run_id
    except Exception:                                        # noqa: BLE001
        pass
    if snapshot_pairs and snapshot_store is None:
        snapshot_store = SnapshotStore(root)
    if snapshot_pairs and snapshot_store is not None:
        try:
            for _name, version_id in snapshot_pairs:
                snapshot_store.register_reference(
                    version_id, 'allocation', f'alloc_{key}',
                    f'allocation:{method}')
        except Exception:                                    # noqa: BLE001
            pass
    snapshot_id = ''
    publish_flag = payload.get('publish', payload.get('snapshot', False))
    if isinstance(publish_flag, str):
        publish_flag = publish_flag.strip().lower() in (
            '1', 'true', 'yes', 'on')
    if publish_flag:
        try:
            if snapshot_store is None:
                snapshot_store = SnapshotStore(root)
            snapshot = snapshot_store.publish({
                'name': str(payload.get('name')
                            or f'allocation_{method}'),
                'kind': 'allocation',
                'source_run_id': ledger_id,
                'params': params_record,
                'metrics': result.metrics,
                'artifacts': [str(chart)] + list(saved_paths),
                'upstream_versions': [version_id
                                      for _name, version_id
                                      in snapshot_pairs],
                'data': [path for _name, path in items] if items else [],
                'payload': {
                    'method': method,
                    'latest_weights': (
                        _safe(result.weights.iloc[-1])
                        if len(result.weights) else {}),
                    'weights': _safe(result.weights.tail(20)),
                    'returns': _safe(result.net.tail(500).rename('net')),
                    'constraints': result.constraints,
                },
            })
            snapshot_id = str(snapshot.get('version_id') or '')
        except Exception:                                    # noqa: BLE001
            snapshot_id = ''
    return {
        'key': key, 'method': method,
        'method_catalog': method_catalog(),
        'metrics': _safe(result.metrics),
        'weights': _safe(result.weights.tail(20)),
        'constraints': _safe(result.constraints),
        'params': _safe(params_record),
        'ledger_run_id': ledger_id,
        'snapshot_id': snapshot_id,
        'snapshot_ids': [version_id for _name, version_id in snapshot_pairs],
        'charts': [{'key': 'allocation', 'title': '多策略分配',
                    'file': str(chart),
                    'url': f'/lab_chart?key=alloc_{key}&chart=allocation'}],
        'n_strategies': int(returns.shape[1]),
    }


def _session_returns(net: pd.Series) -> list[dict]:
    """夜盘 / 日盘收益拆分（有盘中时间才计算）✓"""
    try:
        index = pd.DatetimeIndex(net.index)
    except Exception:                                        # noqa: BLE001
        return []
    if len(index) < 2 or not any(ts.hour or ts.minute for ts in index):
        return []
    sessions = {'night': [], 'day': []}
    for stamp, value in net.items():
        hour = pd.Timestamp(stamp).hour
        key = 'night' if (hour >= 18 or hour < 3) else 'day'
        if pd.notna(value):
            sessions[key].append(float(value))
    rows = []
    for key, label in (('night', '夜盘'), ('day', '日盘')):
        values = sessions[key]
        if not values:
            continue
        series = pd.Series(values, dtype=float)
        rows.append({
            'session': label,
            'count': int(len(series)),
            'total_return': float((1.0 + series).prod() - 1.0),
            'mean': float(series.mean()),
            'volatility': float(series.std(ddof=0)),
            'win_rate': float((series > 0).mean()),
            'best': float(series.max()),
            'worst': float(series.min()),
        })
    return rows


def portfolio_run(payload: dict) -> dict:
    """组合回测（因子表达式 → TopkDropout → 指标 / 图 7 / 台账 ✓）"""
    from ..lab import expr as lab_expr
    from ..lab import report as lab_report
    from ..lab.ledger import Ledger, describe_data
    from ..lab.portfolio import (PortfolioBacktest, PortfolioConfig,
                                 PortfolioResult)

    source = payload.get('data')
    if not source:
        raise ValueError('portfolio 需要 data（{"paths": ...} / {"path": ...}）')
    panel = _load_panel(source)

    try:
        lab_expr.register_catalog(only=(
            'rsi', 'sma', 'ema', 'atr', 'macd', 'bbands', 'cci', 'adx',
            'obv', 'mfi', 'roc', 'stoch', 'willr'))
    except Exception:                                            # noqa: BLE001
        pass
    expression = str(payload.get('factor')
                     or 'CSRank(Ref($close, 20) / $close - 1)')
    factor_specs = payload.get('factors') or []
    signal_path = str(payload.get('signal_path') or '')
    if signal_path and os.path.isfile(signal_path):
        signal = pd.read_csv(signal_path, index_col=0, parse_dates=True)
        signal = signal.reindex(index=panel.dates, columns=panel.instruments)
        expression = f'signal:{os.path.basename(signal_path)}'
    elif isinstance(factor_specs, list) and factor_specs:
        from ..lab.allocation import combine_signals
        frames = {}
        names = []
        for spec in factor_specs:
            if not isinstance(spec, dict):
                continue
            wide, name, _key = _analysis_factor(panel, spec)
            if wide is None or wide.empty:
                continue
            frames[name] = wide.reindex(
                index=panel.dates, columns=panel.instruments)
            names.append(name)
        if not frames:
            raise ValueError('组合因子没有有效数据')
        signal = (next(iter(frames.values())) if len(frames) == 1
                  else combine_signals(frames, method='csrank'))
        expression = ' + '.join(names)
    else:
        signal = lab_expr.Expression(expression).evaluate(panel)

    config = PortfolioConfig(
        topk=_int(payload, 'topk', 5),
        bottomk=_int(payload, 'bottomk', 1),
        long_short=bool(payload.get('long_short')),
        max_weight=float(payload.get('max_weight') or 0.0),
        min_volume=float(payload.get('min_volume') or 0.0),
        n_drop=_int(payload, 'n_drop', 1),
        rebalance=_int(payload, 'rebalance', 1),
        shift=_int(payload, 'shift', 1),
        open_cost=_float(payload, 'open_cost', 0.0005),
        close_cost=_float(payload, 'close_cost', 0.0015),
        min_cost=_float(payload, 'min_cost', 0.0),
        limit_threshold=(None if payload.get('limit_threshold') in (None, '')
                         else _float(payload, 'limit_threshold', 0.095)),
        periods=(_int(payload, 'periods', 0)
                 or infer_periods(panel.dates)),
    )
    result: PortfolioResult = PortfolioBacktest(config).run(panel, signal)

    report = result.report_normal
    ret = report['return'].fillna(0.0)
    cost = report['cost'].fillna(0.0)
    net = ret - cost
    bench = report['bench'].fillna(0.0)
    gross_return = float((1.0 + ret).prod() - 1.0)
    net_return = float((1.0 + net).prod() - 1.0)
    bench_return = float((1.0 + bench).prod() - 1.0)
    # 持仓权重按日展开；贡献 = 前一日权重 × 当日标的收益 ✓
    attribution = []
    session_by_instrument = []
    session_monthly = []
    weights = pd.DataFrame()
    try:
        if not result.positions.empty:
            weights = result.positions.pivot(
                index='datetime', columns='instrument', values='weight')
            weights = weights.reindex(report.index).ffill().fillna(0.0)
            close_returns = panel['close'].pct_change().reindex(report.index)
            for name in weights.columns:
                if name not in close_returns:
                    continue
                values = (weights[name].shift(1)
                          * close_returns[name]).dropna()
                for row in _session_returns(values):
                    session_by_instrument.append(
                        {'instrument': str(name), **row})
                if any(pd.Timestamp(stamp).hour
                       or pd.Timestamp(stamp).minute for stamp in values.index):
                    frame = pd.DataFrame({'value': values})
                    frame['month'] = pd.DatetimeIndex(
                        frame.index).strftime('%Y-%m')
                    frame['session'] = [
                        '夜盘' if (pd.Timestamp(stamp).hour >= 18
                                  or pd.Timestamp(stamp).hour < 3) else '日盘'
                        for stamp in frame.index]
                    for (month, session), group in frame.groupby(
                            ['month', 'session']):
                        session_monthly.append({
                            'instrument': str(name), 'month': str(month),
                            'session': str(session),
                            'contribution': float(group['value'].sum()),
                            'count': int(len(group)),
                        })
            contrib = (weights.shift(1) * close_returns).sum()
            for name, value in contrib.sort_values().items():
                if not np.isfinite(value):
                    continue
                attribution.append({
                    'instrument': str(name),
                    'contribution': float(value),
                    'avg_weight': float(weights[name].mean()),
                })
            attribution = attribution[-10:]
    except Exception:                                        # noqa: BLE001
        attribution = []
    avg_positions = (float((weights > 1e-12).sum(axis=1).mean())
                     if not weights.empty else 0.0)
    capacity = {}
    capacity_total = 0.0
    participation = float(payload.get('capacity_participation') or 0.1)
    participation = min(1.0, max(0.01, participation))
    try:
        if 'volume' in panel:
            volume = panel['volume'].median()
            close_median = panel['close'].median()
            settings = payload.get('contract_settings') or {}
            rows = []
            for name in panel.instruments:
                contract = settings.get(str(name)) or {}
                multiple = float(contract.get('volume_multiple') or 1.0)
                amount = (float(volume.get(name, 0.0) or 0.0)
                          * float(close_median.get(name, 0.0) or 0.0)
                          * multiple)
                if amount > 0:
                    rows.append({'instrument': str(name),
                                 'median_turnover': amount})
            capacity_total = sum(row['median_turnover'] for row in rows)
            target_capital = float(payload.get('capital') or 0.0)
            capacity = {'participation': participation,
                        'total_estimate': capacity_total * participation,
                        'target_capital': target_capital,
                        'required_participation': (
                            target_capital / capacity_total
                            if target_capital and capacity_total else None),
                        'by_instrument': rows}
    except Exception:                                        # noqa: BLE001
        capacity = {}
        capacity_total = 0.0
    max_weight = float(weights.max().max()) if not weights.empty else 0.0
    # 月度归因 / 回撤区间（风险报告用）✓
    risk_summary = {}
    try:
        frame = pd.DataFrame(
            {'net': net, 'bench': bench, 'cost': cost}, index=report.index)
        monthly = frame.resample('ME').agg({
            'net': lambda values: float((1.0 + values).prod() - 1.0),
            'bench': lambda values: float((1.0 + values).prod() - 1.0),
            'cost': 'sum',
        })
        risk_summary['monthly'] = [
            {'period': str(index), 'net': float(row['net']),
             'bench': float(row['bench']), 'cost': float(row['cost']),
             'excess': float(row['net'] - row['bench'])}
            for index, row in monthly.iterrows()
        ]
        equity = (1.0 + net).cumprod()
        drawdown = equity / equity.cummax() - 1.0
        risk_summary['drawdowns'] = [
            {'date': str(index), 'drawdown': float(value)}
            for index, value in drawdown.nsmallest(5).items()
        ]
    except Exception:                                        # noqa: BLE001
        risk_summary = {}
    session_stats = _session_returns(net)
    extra_metrics = {
        'gross_return': gross_return,
        'net_return': net_return,
        'bench_return': bench_return,
        'excess_return': net_return - bench_return,
        'win_rate': float((net > 0).mean()),
        'avg_positions': avg_positions,
        'max_weight': max_weight,
        'capacity_total': capacity_total,
    }

    theme = str(payload.get('theme') or 'dark')
    chart_height = int(payload.get('chart_height') or 900)
    key = hashlib.sha1(json.dumps({
        'data': source, 'factor': expression, 'factors': factor_specs,
        'theme': theme, 'chart_height': chart_height,
        'config': {
            'topk': config.topk, 'bottomk': config.bottomk,
            'long_short': config.long_short,
            'max_weight': config.max_weight,
            'min_volume': config.min_volume,
            'capacity_participation': participation,
            'n_drop': config.n_drop, 'rebalance': config.rebalance, 'shift': config.shift,
            'open_cost': config.open_cost, 'close_cost': config.close_cost,
            'min_cost': config.min_cost,
            'limit_threshold': config.limit_threshold,
            'periods': config.periods,
        },
    }, sort_keys=True, default=str).encode('utf-8')).hexdigest()[:12]
    directory = _portfolio_root() / key
    directory.mkdir(parents=True, exist_ok=True)

    files = result.save(directory)
    chart_path = directory / 'portfolio.html'
    if not chart_path.is_file() or payload.get('refresh'):
        lab_report.portfolio_report(
            result.report_normal, height=chart_height,
            theme=theme).save_html(str(chart_path))
    raw_metrics = dict(result.metrics())
    raw_metrics.update(extra_metrics)
    metrics = {key_: _safe(value) for key_, value in raw_metrics.items()}
    summary = {'config': {
        'topk': config.topk, 'bottomk': config.bottomk,
        'long_short': config.long_short, 'max_weight': config.max_weight,
        'min_volume': config.min_volume, 'n_drop': config.n_drop,
        'capacity_participation': participation,
        'rebalance': config.rebalance, 'shift': config.shift,
        'open_cost': config.open_cost, 'close_cost': config.close_cost,
        'limit_threshold': config.limit_threshold,
    }, 'factor': expression, 'n_positions': int(
        result.positions['instrument'].nunique()
        if not result.positions.empty else 0),
        'n_trades': int(len(result.trades)),
        'attribution': _safe(attribution),
        'exposure': _safe({'avg_positions': avg_positions,
                           'max_weight': max_weight}),
        'capacity': _safe(capacity),
        'session_stats': _safe(session_stats),
        'session_by_instrument': _safe(session_by_instrument),
        'session_monthly': _safe(session_monthly)}

    ledger_id = ''
    if payload.get('record', True):
        try:
            ledger = Ledger(str(payload.get('ledger_root') or default_root()))
            data_entries = []
            if isinstance(source, dict) and isinstance(source.get('paths'), dict):
                for name, path in source['paths'].items():
                    entry = describe_data(str(path)) if os.path.isfile(
                        str(path)) else {'path': str(path)}
                    entry['instrument'] = str(name)
                    data_entries.append(entry)
            record = ledger.record(
                run_id=f'BT-{key.upper()}',      # 同一组参数重复跑 → 不重复写 ✓
                stage=str(payload.get('stage') or 'backtest'),
                strategy=str(payload.get('name') or 'portfolio'),
                params={'factor': expression, **summary['config']},
                metrics=metrics,
                data=data_entries,
                artifacts=[str(chart_path), *[str(item) for item in files]],
                tags=['portfolio'],
                notes=str(payload.get('notes') or ''))
            ledger_id = record.run_id
        except Exception as error:                               # noqa: BLE001
            ledger_id = f'(台账写入失败: {type(error).__name__})'

    return {
        'key': key,
        'metrics': metrics,
        'summary': summary,
        'attribution': _safe(attribution),
        'risk': _safe(risk_summary),
        'session_stats': _safe(session_stats),
        'session_by_instrument': _safe(session_by_instrument),
        'session_monthly': _safe(session_monthly),
        'capacity': _safe(capacity),
        'ledger_run_id': ledger_id,
        'files': {'chart': str(chart_path), 'csv': [str(item) for item in files]},
        'charts': [{'key': 'portfolio', 'title': '组合报告',
                    'file': str(chart_path),
                    'url': f'/lab_chart?key={key}&chart=portfolio'}],
    }


# ---------------------------------------------------------------------------
# 9) 工作流（qrun-lite：配置 → 全部产物 + 台账）
# ---------------------------------------------------------------------------
def _copy_charts(result, key: str) -> list[dict]:
    """把 workflow 生成的 HTML 复制到图表缓存（复用 `/lab_chart` 路由 ✓）"""
    import shutil

    target = _charts_root() / key
    target.mkdir(parents=True, exist_ok=True)
    order = ['group_cum', 'distribution', 'ic', 'monthly_ic', 'ic_hist',
             'qq', 'autocorr', 'portfolio']
    items = []
    charts = getattr(result, 'charts', {}) or {}
    for name in order:
        source = charts.get(name)
        if not source or not Path(source).is_file():
            continue
        destination = target / f'{name}.html'
        try:
            shutil.copyfile(source, destination)
        except OSError:
            continue
        items.append({
            'key': name,
            'title': CHART_TITLES.get(name, '组合报告'),
            'file': str(destination),
            'url': f'/lab_chart?key={key}&chart={name}',
        })
    return items


def workflow_run(payload: dict) -> dict:
    """运行 ``minibt.lab.workflow`` 并返回摘要 / 图表 / 台账 ✓"""
    from ..lab import workflow as lab_workflow

    raw = payload.get('config')
    if not raw:
        raise ValueError('workflow 需要 config（JSON 对象或 YAML/JSON 路径）')
    config = lab_workflow.load_config(raw)
    result = lab_workflow.run(
        config,
        root=payload.get('root') or None,
        record=bool(payload.get('record', True)),
        theme=str(payload.get('theme') or 'dark'))

    key = hashlib.sha1(json.dumps(config, sort_keys=True, default=str)
                       .encode('utf-8')).hexdigest()[:12]
    items = _copy_charts(result, key)
    summary = dict(result.summary or {})
    summary['key'] = key
    summary['charts'] = [{'key': item['key'], 'title': item['title'],
                          'url': item['url']} for item in items]
    return {
        'key': key,
        'summary': _safe(summary),
        'metrics': _safe(summary.get('metrics') or {}),
        'ledger_run_id': summary.get('ledger_id') or '',
        'output': summary.get('output') or '',
        'charts': items,
        'files': {'signal': os.path.join(summary.get('output') or '',
                                         'signal.csv')
                  if summary.get('output') else ''},
    }


def overview(payload: dict | None = None) -> dict:
    """实验室总览：端点 + 流水线状态 + 台账条数 ✓"""
    payload = payload or {}
    root = str(payload.get('root') or default_root())
    migrated = migrate_legacy_continuous()
    from ..lab.gates import Pipeline
    from ..lab.ledger import Ledger

    try:
        status = _records(Pipeline(root).status())
    except Exception as error:                                   # noqa: BLE001
        status = [{'error': repr(error)}]
    try:
        runs = len(Ledger(root).records())
    except Exception:                                            # noqa: BLE001
        runs = 0
    try:
        from .research import local_data_names
        data_names = local_data_names()
    except Exception:                                            # noqa: BLE001
        data_names = []
    return {'root': root, 'endpoints': describe(), 'pipeline': status,
            'ledger_runs': runs, 'data_names': data_names,
            'migrated_continuous': migrated}


# ---------------------------------------------------------------------------
# 6) 发布向导（M6）：阶段状态 / 一键检查 / 风险预算
# ---------------------------------------------------------------------------
#: 允许「一键推进」的四个阶段（research 只是写假设，没有数值门槛 ✓）
WIZARD_STAGES = ('backtest', 'robustness', 'papertrade', 'live')

#: 阶段中文名（前端 / 报告共用 ✓）
STAGE_LABELS = {
    'backtest': '回测',
    'robustness': '稳健性',
    'papertrade': '模拟盘',
    'live': '实盘',
}


def _fmt(value) -> str:
    """数值 → 报告里的短字符串（NaN / None → ``—``）"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return '—'
    if not math.isfinite(number):
        return '—'
    return f'{number:.4g}'


def _write_text(path: Path, lines) -> str:
    """写 Markdown（自动建目录 ✓）"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(lines).rstrip() + '\n', encoding='utf-8')
    return str(path)


def _latest(records, stage: str):
    """某个阶段最近的一条台账记录（没有 → None ✓）"""
    items = [item for item in records if item.stage == stage]
    return items[-1] if items else None


def _risk_rows(payload: dict, backtest=None) -> list[dict]:
    """风险预算表的行（数值能算就算，算不出写「待填」✓）"""
    def _number(name, default=0.0):
        try:
            value = float(payload.get(name))
        except (TypeError, ValueError):
            return float(default)
        return value if math.isfinite(value) else float(default)

    capital = _number('total_capital')
    risk_trade = _number('risk_per_trade', 0.01)
    daily = _number('daily_loss', 0.02)

    metrics = dict(getattr(backtest, 'metrics', None) or {})
    try:
        observed = abs(float(metrics.get('max_drawdown')))
    except (TypeError, ValueError):
        observed = None
    if not observed or not math.isfinite(observed):
        observed = None

    warn = payload.get('max_drawdown_warn')
    try:
        warn = float(warn)
        if not math.isfinite(warn) or warn <= 0:
            warn = None
    except (TypeError, ValueError):
        warn = None
    if warn is None:
        # 回测观测回撤的 1.5 倍，且不低于 10% ✓
        warn = max((observed or 0.0) * 1.5, 0.10)

    return [
        {'item': '账户总资金', 'value': f'{capital:g}' if capital else '待填',
         'note': '实盘账户权益（生成后可手改）'},
        {'item': '单策略最大风险', 'value': f'{risk_trade:.1%}',
         'note': '单笔亏损上限占总资金比例'},
        {'item': '单笔最大亏损',
         'value': f'{capital * risk_trade:g}' if capital else '待填',
         'note': '硬止损，不靠情绪'},
        {'item': '单日最大亏损', 'value': f'{daily:.1%}',
         'note': '触发即停止当天交易'},
        {'item': '最大回撤警戒线', 'value': f'-{warn:.1%}',
         'note': (f'回测观测回撤 {observed:.1%} × 1.5' if observed
                  else '触发即停止实盘')},
        {'item': '最大连续亏损次数',
         'value': str(payload.get('max_loss_streak') or 5),
         'note': '触发即复盘'},
        {'item': '手续费 / 滑点假设',
         'value': str(payload.get('cost') or '滑点保守值'),
         'note': '与回测口径一致'},
        {'item': '是否允许人工干预',
         'value': str(payload.get('manual') or '只允许停机，不干预方向'),
         'note': '写进复盘'},
    ]


def _wizard_status(root: str, pipeline, ledger) -> dict:
    """五阶段状态 + 每阶段最近一条记录（前端据此启用按钮 ✓）"""
    records = ledger.records()
    stages = []
    for stage in WIZARD_STAGES:
        state = pipeline.stage_state(stage)
        latest = _latest(records, stage)
        allowed, reasons = pipeline.can_advance(stage)
        stages.append({
            'stage': stage,
            'label': STAGE_LABELS.get(stage, stage),
            'passed': bool(state.get('passed')),
            'checked_at': state.get('checked_at') or '',
            'run_id': state.get('run_id') or '',
            'failures': state.get('failures') or [],
            'available_run': latest.run_id if latest else '',
            'available_metrics': _safe(latest.metrics) if latest else {},
            'can_check': bool(allowed),
            'blockers': [] if allowed else reasons,
        })
    gates_dir = Path(root) / 'gates'
    gates = sorted(gates_dir.glob('*_passed.md')) if gates_dir.is_dir() else []
    risk_path = Path(root) / 'live' / 'risk_budget.md'
    return {
        'root': root,
        'stages': stages,
        'ready_for_live': all(pipeline.passed(item)
                              for item in WIZARD_STAGES[:3]),
        'artifacts': [str(path) for path in gates],
        'risk_budget': str(risk_path) if risk_path.is_file() else '',
    }


def _wizard_risk(root: str, payload: dict) -> dict:
    """生成 / 刷新风险预算表（`strategy-lab/live/risk_budget.md` ✓）"""
    from ..lab.ledger import Ledger

    ledger = Ledger(root)
    backtest = _latest(ledger.records(), 'backtest')
    rows = _risk_rows(payload, backtest)
    lines = [
        '# 风险预算表',
        '',
        f'> 生成时间：{datetime.now():%Y-%m-%d %H:%M} · '
        f'回测记录：{backtest.run_id if backtest else "无"}',
        '',
        '| 项目 | 数值 | 说明 |',
        '| --- | --- | --- |',
        *[f"| {row['item']} | {row['value']} | {row['note']} |"
          for row in rows],
        '',
        '> 上实盘前把「待填」补完；任何一条超限 → 当天停策略。',
    ]
    path = _write_text(Path(root) / 'live' / 'risk_budget.md', lines)
    return {'root': root, 'rows': rows, 'path': path,
            'run_id': backtest.run_id if backtest else ''}


def _wizard_advance(root: str, payload: dict) -> dict:
    """一键检查某一阶段：过 → 写通过记录；不过 → 原样返回失败原因 ✓"""
    from ..lab.gates import Pipeline
    from ..lab.ledger import Ledger

    stage = str(payload.get('stage') or '')
    if stage not in WIZARD_STAGES:
        raise ValueError(f'stage 只能是 {WIZARD_STAGES}，收到 {stage!r}')

    pipeline = Pipeline(root)
    # ★ 「不许跳级」：前一步没过，本步的 advance 直接拒绝（前端按钮也会禁用 ✓）
    index = WIZARD_STAGES.index(stage)
    blockers = [item for item in WIZARD_STAGES[:index]
                if not pipeline.passed(item)]
    if blockers:
        return {
            'ok': False,
            'stage': stage,
            'label': STAGE_LABELS.get(stage, stage),
            'locked': True,
            'blockers': blockers,
            'summary': {'stage': stage, 'passed': False,
                        'n_rules': 0, 'n_failed': len(blockers),
                        'failures': [f'{STAGE_LABELS.get(item, item)}未通过'
                                     for item in blockers]},
            'rules': [],
            'artifacts': [],
        }

    ledger = Ledger(root)
    metrics = payload.get('metrics')
    run_id = str(payload.get('run_id') or '')
    if not isinstance(metrics, dict) or not metrics:
        record = (ledger.get(run_id) if run_id
                  else _latest(ledger.records(), stage))
        if record is None:
            raise ValueError(
                f'还没有「{stage}」的台账记录：先跑一次并写 Ledger，'
                '或在 payload.metrics 里直接给指标')
        metrics = dict(record.metrics)
        run_id = record.run_id

    report = pipeline.check(stage, metrics, run_id=run_id or None)
    result = {
        'ok': bool(report.passed),
        'stage': stage,
        'label': STAGE_LABELS.get(stage, stage),
        'run_id': run_id,
        'summary': _safe(report.summary()),
        'rules': _safe(report.results),
        'artifacts': [],
    }
    if not report.passed:
        return result

    lines = [
        f'# {result["label"]}阶段通过记录',
        '',
        f'> {datetime.now():%Y-%m-%d %H:%M} · run_id: {run_id or "—"}',
        '',
        '## 指标',
        '',
        '| 指标 | 数值 |',
        '| --- | --- |',
        *[f'| {key} | {_fmt(value)} |'
          for key, value in sorted(metrics.items())],
        '',
        '## 门槛',
        '',
        '| 指标 | 条件 | 实际 | 通过 |',
        '| --- | --- | --- | --- |',
        *[f"| {item['metric']} | {item['op']} {item['value']:g} | "
          f"{_fmt(item['actual'])} | {'是' if item['passed'] else '否'} |"
          for item in report.results],
    ]
    path = _write_text(Path(root) / 'gates' / f'{stage}_passed.md', lines)
    result['artifacts'].append(path)

    # 回测通过 → 自动准备风险预算表（还没有才建，别覆盖用户手改 ✓）
    risk_path = Path(root) / 'live' / 'risk_budget.md'
    if stage == 'backtest' and not risk_path.is_file():
        result['artifacts'].append(_wizard_risk(root, {})['path'])

    status = _wizard_status(root, pipeline, ledger)
    result['status'] = status
    result['ready_for_live'] = status['ready_for_live']
    return result


def wizard(payload: dict) -> dict:
    """发布向导：``status`` / ``advance`` / ``risk`` ✓"""
    from ..lab.gates import Pipeline
    from ..lab.ledger import Ledger

    root = str(payload.get('root') or default_root())
    action = str(payload.get('action') or 'status')
    if action == 'status':
        return _wizard_status(root, Pipeline(root), Ledger(root))
    if action == 'advance':
        return _wizard_advance(root, payload)
    if action == 'risk':
        return _wizard_risk(root, payload)
    raise ValueError(f'未知 action：{action!r}（status / advance / risk）')


# ---------------------------------------------------------------------------
# 分发
# ---------------------------------------------------------------------------
_HANDLERS = {
    'lab_factor': factor_eval,
    'lab_factor_corr': factor_corr,
    'lab_factor_combine': factor_combine,
    'lab_allocation': allocation_run,
    'lab_signal_study': signal_study,
    'lab_apply_run': apply_run,
    'lab_notebook': notebook_action,
    'lab_columns': columns,
    'lab_local_data': local_data,
    'lab_local_tdx': local_tdx,
    'lab_contract_info': contract_info,
    'lab_job_start': job_start,
    'lab_job_status': job_status,
    'lab_job_cancel': job_cancel,
    'lab_job_queue': job_queue,
    'lab_indicator_catalog': indicator_catalog,
    'lab_indicator_probe': indicator_probe,
    'lab_overfit': overfit,
    'lab_scan': scan_plateau,
    'lab_walkforward': walkforward,
    'lab_lookahead': lookahead,
    'lab_snapshot': snapshot,
    'lab_gate': gate_check,
    'lab_pipeline': pipeline_status,
    'lab_ledger': ledger,
    'lab_wizard': wizard,
    'lab_charts': charts,
    'lab_analyze': analyze,
    'lab_summary': summary_chart,
    'lab_strategy_backtest': strategy_backtest,
    'lab_strategy_optimize': strategy_optimize,
    'lab_optimize_options': optimize_options,
    'lab_signal': latest_signal,
    'lab_library': library,
    'lab_roll': roll_contracts_endpoint,
    'lab_templates': templates,
    'lab_candidates': candidates,
    'lab_gpg': gpg_action,
    'lab_report': research_report,
    'lab_reproduce': reproduce,
    'lab_batch': batch_experiments,
    'lab_verdict': verdict,
    'lab_portfolio': portfolio_run,
    'lab_workflow': workflow_run,
    'lab': overview,
}


def _normalize(name: str) -> str:
    name = str(name or '').strip()
    if not name:
        return 'lab'
    return name if name.startswith('lab') else f'lab_{name}'


def dispatch(name: str, payload: dict | None = None, **kwargs) -> dict:
    """按命令名分发（``factor`` / ``lab_factor`` 都行 ✓）

    Raises:
        KeyError: 未知端点（消息里带可用列表）
        ValueError / FileNotFoundError: 参数 / 数据问题（前端提示原文 ✓）
    """
    cmd = _normalize(name)
    handler = _HANDLERS.get(cmd)
    if handler is None:
        raise KeyError(f'未知端点 {name!r}；可用：{", ".join(_HANDLERS)}')
    if kwargs:
        # 只有 walk-forward 允许注入 runner（测试 / 自定义回测 ✓）
        if cmd != 'lab_walkforward':
            raise TypeError(f'{cmd} 不接受额外参数：{list(kwargs)}')
        return handler(payload or {}, **kwargs)
    return handler(payload or {})
