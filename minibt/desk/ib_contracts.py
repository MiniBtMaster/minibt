# -*- coding: utf-8 -*-
"""IB（Interactive Brokers）**期货合约解析** —— 纯数据，离线可测 ✓

`ib_feed` 以前只认 `IB.AAPL`（股票）和 `IB.EUR.USD`（外汇现金）；期货一律
不支持。这个模块把 `IB.ESZ2026` / `IB.ES` / `IB.MESZ6` 这样的写法解析成
结构化合约（标的 / 月份 / 交易所 / 币种 / 乘数 / 最小跳动），`ib_feed`
拿它去构造 `ib_insync.Future(...)` / `ContFuture(...)` ✓

支持的写法::

    IB.ESZ2026     期货 + 月份码 + 4 位年（2026 年 12 月）
    IB.ESZ26       期货 + 月份码 + 2 位年（同上）
    IB.ESZ6        1 位年 → 2020 年代（Z6 = 2026-12）
    IB.ES          **连续合约**（主力/连续，→ ib_insync `ContFuture`）

⚠ 合约规格（交易所 / 乘数 / 最小跳动 / 月份循环）是**静态参考值**，
  以 IB 合约详情为准；表里没有的 root 也允许解析（`known=False`），
  只是交易所 / 币种要调用方自己给（默认 SMART / USD）✓
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any

#: 期货月份码（CME 规则：1 月 = F，跳过 I / L）
MONTH_CODES: dict[str, int] = {
    'F': 1, 'G': 2, 'H': 3, 'J': 4, 'K': 5, 'M': 6,
    'N': 7, 'Q': 8, 'U': 9, 'V': 10, 'X': 11, 'Z': 12,
}
#: 反向：月份 → 月份码（拼 `IB.ESZ2026` 用 ✓）
MONTH_LETTERS: dict[int, str] = {value: key for key, value in MONTH_CODES.items()}

#: `root` + 月份码 + 年份（2 / 4 位）—— root 用**惰性**匹配，`NQZ2026` →
#: root `NQ` + `Z` + `2026`（NQ 末尾的 Q 也是月份码，靠年份是数字区分 ✓）
_MONTH_RE = re.compile(r'^([A-Z][A-Z0-9]{0,5}?)([FGHJKMNQUVXZ])(\d+)$')
_ROOT_RE = re.compile(r'^[A-Z][A-Z0-9]{0,5}$')

#: 单季（H M U Z）
_QUARTER = (3, 6, 9, 12)
#: 全部 12 个月
_ALL = tuple(range(1, 13))


def _spec(exchange: str, currency: str, multiplier: float, tick: float,
          name: str, months: tuple[int, ...] = _ALL, popular: bool = False
          ) -> dict[str, Any]:
    return {'exchange': exchange, 'currency': currency,
            'multiplier': multiplier, 'tick': tick, 'name': name,
            'months': months, 'popular': popular}


#: 常见外盘期货规格：`root -> 规格`（`popular=True` 的会出现在合约清单里 ✓）
FUTURES_SPECS: dict[str, dict[str, Any]] = {
    # ---------------------------------------------------------- 股指（CME）
    'ES': _spec('CME', 'USD', 50, 0.25, '标普 500 期货', _QUARTER, True),
    'MES': _spec('CME', 'USD', 5, 0.25, '微型标普 500', _QUARTER, True),
    'NQ': _spec('CME', 'USD', 20, 0.25, '纳斯达克 100 期货', _QUARTER, True),
    'MNQ': _spec('CME', 'USD', 2, 0.25, '微型纳斯达克 100', _QUARTER, True),
    'YM': _spec('CBOT', 'USD', 5, 1, '道琼斯 30 期货', _QUARTER, True),
    'MYM': _spec('CBOT', 'USD', 0.5, 1, '微型道琼斯 30', _QUARTER),
    'RTY': _spec('CME', 'USD', 50, 0.1, '罗素 2000 期货', _QUARTER, True),
    'M2K': _spec('CME', 'USD', 5, 0.1, '微型罗素 2000', _QUARTER),
    'NKD': _spec('CME', 'USD', 5, 5, '日经 225（美元）', _QUARTER),
    'VX': _spec('CFE', 'USD', 1000, 0.01, 'VIX 波动率期货', _ALL, True),
    # ---------------------------------------------------------- 能源（NYMEX）
    'CL': _spec('NYMEX', 'USD', 1000, 0.01, 'WTI 原油期货', _ALL, True),
    'MCL': _spec('NYMEX', 'USD', 100, 0.01, '微型 WTI 原油', _ALL),
    'NG': _spec('NYMEX', 'USD', 10000, 0.001, '天然气期货', _ALL, True),
    'MNG': _spec('NYMEX', 'USD', 1000, 0.001, '微型天然气'),
    'RB': _spec('NYMEX', 'USD', 42000, 0.0001, 'RBOB 汽油期货', _ALL),
    'HO': _spec('NYMEX', 'USD', 42000, 0.0001, '取暖油期货', _ALL),
    # ---------------------------------------------------------- 金属（COMEX）
    'GC': _spec('COMEX', 'USD', 100, 0.1, 'COMEX 黄金期货', _ALL, True),
    'MGC': _spec('COMEX', 'USD', 10, 0.1, '微型黄金', _ALL),
    'SI': _spec('COMEX', 'USD', 5000, 0.005, 'COMEX 白银期货', _ALL, True),
    'SIL': _spec('COMEX', 'USD', 1000, 0.005, '微型白银', _ALL),
    'HG': _spec('COMEX', 'USD', 25000, 0.0005, 'COMEX 铜期货', _ALL, True),
    'PL': _spec('NYMEX', 'USD', 50, 0.1, '铂金期货', _ALL),
    'PA': _spec('NYMEX', 'USD', 100, 0.1, '钯金期货', _ALL),
    # ---------------------------------------------------------- 农产品（CBOT）
    'ZC': _spec('CBOT', 'USD', 50, 0.25, '玉米期货', (3, 5, 7, 9, 12), True),
    'ZS': _spec('CBOT', 'USD', 50, 0.25, '大豆期货',
                (1, 3, 5, 7, 8, 9, 11), True),
    'ZW': _spec('CBOT', 'USD', 50, 0.25, '小麦期货', (3, 5, 7, 9, 12), True),
    'ZM': _spec('CBOT', 'USD', 100, 0.1, '豆粕期货',
                (1, 3, 5, 7, 8, 9, 10, 12)),
    'ZL': _spec('CBOT', 'USD', 600, 0.01, '豆油期货',
                (1, 3, 5, 7, 8, 9, 10, 12)),
    'ZO': _spec('CBOT', 'USD', 50, 0.25, '燕麦期货', (3, 5, 7, 9, 12)),
    'KE': _spec('CBOT', 'USD', 50, 0.25, 'KC 小麦期货', (3, 5, 7, 9, 12)),
    'HE': _spec('CME', 'USD', 40000, 0.025, '瘦肉猪期货', _ALL),
    'LE': _spec('CME', 'USD', 40000, 0.025, '活牛期货', _ALL),
    'GF': _spec('CME', 'USD', 500, 0.025, '育肥牛期货', _ALL),
    # ---------------------------------------------------------- 利率（CBOT/CME）
    'ZB': _spec('CBOT', 'USD', 1000, 1 / 32, '30 年美债期货', _QUARTER, True),
    'ZN': _spec('CBOT', 'USD', 1000, 1 / 64, '10 年美债期货', _QUARTER, True),
    'ZF': _spec('CBOT', 'USD', 1000, 1 / 128, '5 年美债期货', _QUARTER),
    'ZT': _spec('CBOT', 'USD', 2000, 1 / 128, '2 年美债期货', _QUARTER),
    'ZQ': _spec('CBOT', 'USD', 4167, 0.0025, '联邦基金利率期货', _ALL),
    'GE': _spec('CME', 'USD', 2500, 0.0025, '欧元美元期货', _QUARTER),
    'SR3': _spec('CME', 'USD', 2500, 0.0025, 'SOFR 3 个月期货', _QUARTER),
    # ---------------------------------------------------------- 外汇（CME）
    '6E': _spec('CME', 'USD', 125000, 0.00005, '欧元期货', _QUARTER, True),
    '6B': _spec('CME', 'USD', 62500, 0.0001, '英镑期货', _QUARTER),
    '6J': _spec('CME', 'USD', 12500000, 0.0000005, '日元期货', _QUARTER),
    '6A': _spec('CME', 'USD', 100000, 0.00005, '澳元期货', _QUARTER),
    '6C': _spec('CME', 'USD', 100000, 0.00005, '加元期货', _QUARTER),
    '6S': _spec('CME', 'USD', 125000, 0.00005, '瑞郎期货', _QUARTER),
    '6N': _spec('CME', 'USD', 100000, 0.00005, '纽元期货', _QUARTER),
    '6M': _spec('CME', 'USD', 400000, 0.000005, '墨西哥比索期货', _ALL),
    # ---------------------------------------------------------- 软商品（ICE US）
    'SB': _spec('ICEUS', 'USD', 112000, 0.01, '11 号糖期货', (3, 5, 7, 10)),
    'KC': _spec('ICEUS', 'USD', 37500, 0.05, '咖啡期货',
                (3, 5, 7, 9, 12)),
    'CC': _spec('ICEUS', 'USD', 10, 1, '可可期货', (3, 5, 7, 9, 12)),
    'CT': _spec('ICEUS', 'USD', 50000, 0.01, '棉花期货', (3, 5, 7, 10, 12)),
    'OJ': _spec('ICEUS', 'USD', 15000, 0.05, '橙汁期货', (1, 3, 5, 7, 9, 11)),
    # ---------------------------------------------------------- 加密（CME）
    'BTC': _spec('CME', 'USD', 5, 5, '比特币期货（5 BTC）', _ALL, True),
    'MBT': _spec('CME', 'USD', 0.1, 5, '微型比特币期货', _ALL),
    'ETH': _spec('CME', 'USD', 50, 0.5, '以太坊期货（50 ETH）', _ALL),
    # ---------------------------------------------------------- 欧交所（EUREX）
    'FDAX': _spec('EUREX', 'EUR', 25, 1, 'DAX 期货', _QUARTER),
    'FESX': _spec('EUREX', 'EUR', 50, 1, 'Euro Stoxx 50 期货', _QUARTER),
    'FGBL': _spec('EUREX', 'EUR', 100000, 0.01, '德国 10 年国债期货',
                  _QUARTER),
    'FGBM': _spec('EUREX', 'EUR', 100000, 0.01, '德国 5 年国债期货',
                  _QUARTER),
    'FGBS': _spec('EUREX', 'EUR', 100000, 0.005, '德国 2 年国债期货',
                  _QUARTER),
}


def spec_of(root: Any) -> dict[str, Any] | None:
    """`ES` → 规格 dict（表里没有 → None）✓"""
    key = str(root or '').strip().upper()
    spec = FUTURES_SPECS.get(key)
    return dict(spec) if isinstance(spec, dict) else None


def _year(text: str) -> int:
    """年份文本 → 4 位年（2 位：`70+` 算 19xx；1 位：2020 年代）✓"""
    if len(text) == 4:
        return int(text)
    if len(text) == 2:
        value = int(text)
        return 1900 + value if value >= 70 else 2000 + value
    return 2020 + int(text)                  # 1 位（`Z6` → 2026）✓


def parse(symbol: Any) -> dict[str, Any]:
    """解析一个 IB 期货代码（可带 `IB.` 前缀）→ 结构化合约 ✓

    返回 `{'ok': False, 'error': …}` 或::

        {'ok': True, 'symbol': 'IB.ESZ2026', 'root': 'ES', 'year': 2026,
         'month': 12, 'last_trade': '202612', 'exchange': 'CME',
         'currency': 'USD', 'multiplier': 50, 'tick': 0.25,
         'name': '标普 500 期货', 'known': True, 'continuous': False}
    """
    code = str(symbol or '').strip().upper()
    if code.startswith('IB.'):
        code = code[3:]
    code = code.replace(' ', '').replace('-', '').replace('/', '')
    if not code:
        return {'ok': False, 'error': '需要合约代码（如 IB.ESZ2026 / IB.ES）'}
    if '.' in code:
        return {'ok': False,
                'error': f'`{code}` 不是期货形态（外汇现金是 IB.EUR.USD）'}
    match = _MONTH_RE.match(code)
    if match:
        root, letter, year_text = match.groups()
        if len(year_text) not in (1, 2, 4):
            return {'ok': False,
                    'error': f'年份只能写 1 / 2 / 4 位：{year_text}'}
        year = _year(year_text)
        if not (1950 <= year <= 2200):
            return {'ok': False, 'error': f'年份不合理：{year_text}'}
        month = MONTH_CODES[letter]
        last_trade = f'{year:04d}{month:02d}'
    else:
        if not _ROOT_RE.match(code):
            return {'ok': False,
                    'error': f'看不懂的期货代码：{code}（例：ESZ2026 / ES）'}
        root, month, year, last_trade = code, 0, 0, ''
    spec = spec_of(root)
    known = spec is not None
    if not last_trade and not known:
        return {'ok': False,
                'error': (f'`{code}` 既不是已知期货 root，也没写月份 → '
                          '写成 ESZ2026 / ES 这种形式')}
    spec = spec or {}
    return {
        'ok': True,
        'symbol': f'IB.{code}',
        'root': root,
        'year': year,
        'month': month,
        'last_trade': last_trade,
        'continuous': not last_trade,
        'exchange': str(spec.get('exchange') or 'SMART'),
        'currency': str(spec.get('currency') or 'USD'),
        'multiplier': spec.get('multiplier') or 1,
        'tick': spec.get('tick') or 0.01,
        'name': str(spec.get('name') or root),
        'known': known,
    }


def is_future(symbol: Any) -> bool:
    """能不能当期货解析（`IB.ESZ2026` / `IB.ES` → True；`IB.AAPL` → False）✓"""
    return bool(parse(symbol).get('ok'))


def last_trade_text(info: dict[str, Any]) -> str:
    """`{'year': 2026, 'month': 12}` → `2026-12`（没写月份 → `连续`）✓"""
    if not info.get('last_trade'):
        return '连续'
    return f'{int(info.get("year") or 0):04d}-{int(info.get("month") or 0):02d}'


def front_month(root: Any, today: _dt.date | None = None
                ) -> tuple[int, int] | None:
    """root 的**最近到期月份** → `(年, 月)`（未知 root / 没有月份循环 → None）

    近似规则：取「月份循环里 >= 当前月」的第一个（当月仍算主力 —— 真实换月
    要看持仓量，这里只给一个能下单的合约 ✓）。
    """
    spec = spec_of(root)
    if not spec:
        return None
    months = tuple(sorted(int(item) for item in (spec.get('months') or _ALL)))
    if not months:
        return None
    day = today or _dt.date.today()  # noqa: DTZ011
    for year in (day.year, day.year + 1):
        for month in months:
            if (year, month) >= (day.year, day.month):
                return year, month
    return day.year + 1, months[0]


def front_symbol(root: Any, today: _dt.date | None = None) -> str:
    """root → 最近到期合约的 IB 代码（`ES` → `IB.ESZ2026`）✓"""
    found = front_month(root, today)
    if not found:
        return ''
    year, month = found
    letter = MONTH_LETTERS.get(int(month), '')
    if not letter:
        return ''
    return f'IB.{str(root).upper()}{letter}{year:d}'


def list_symbols(today: _dt.date | None = None, popular_only: bool = True
                 ) -> list[dict[str, Any]]:
    """合约清单（给 `IbFeed.contracts('IB_FUT')` 用 ✓）；每行含 symbol / name"""
    out: list[dict[str, Any]] = []
    for root, spec in FUTURES_SPECS.items():
        if popular_only and not spec.get('popular'):
            continue
        symbol = front_symbol(root, today)
        if not symbol:
            continue
        out.append({'symbol': symbol, 'root': root,
                    'name': str(spec.get('name') or root),
                    'exchange': str(spec.get('exchange') or ''),
                    'currency': str(spec.get('currency') or 'USD'),
                    'multiplier': spec.get('multiplier'),
                    'tick': spec.get('tick')})
    out.sort(key=lambda row: row['root'])
    return out


# ---------------------------------------------------------------- 交易所别名
#: 规格表里的交易所 → IB 实际能认的名字（**第一个是首选**）✓
#:
#: IB 各产品的 exchange 字段并不总是「交易所全名」：`GLOBEX`≈`CME`、
#: `ECBOT`≈`CBOT`、软商品老代码是 `NYBOT`；EUREX 里有产品挂 `DTB`。
#: qualify 失败时按这张表依次换一遍即可（不用瞎猜）✓
EXCHANGE_ALIASES: dict[str, tuple[str, ...]] = {
    'CME': ('CME', 'GLOBEX'),
    'CBOT': ('CBOT', 'ECBOT'),
    'NYMEX': ('NYMEX',),
    'COMEX': ('COMEX',),
    'ICEUS': ('ICEUS', 'NYBOT'),
    'CFE': ('CFE',),
    'EUREX': ('EUREX', 'DTB'),
    'SMART': ('SMART',),
}


def exchange_candidates(exchange: Any) -> list[str]:
    """交易所（规格表里的名字）→ IB 依次该试的名字（首选在前）✓"""
    code = str(exchange or '').strip().upper()
    if not code:
        return ['SMART']
    known = EXCHANGE_ALIASES.get(code)
    return list(known) if known else [code, 'SMART']


# ---------------------------------------------------------------- 自检
def check(symbol: Any) -> dict[str, Any]:
    """**qualify 之前先自检**：能一眼看出这份合约哪里可能被 IB 拒 ✓

    返回 `{'ok', 'info', 'warnings', 'hint'}`：
    * `ok=False` → 连解析都过不了（代码形态不对）；
    * `warnings` 逐条给原因（root 不在规格表 / 交易所是猜的 / 月份不在
      该品种的月份循环里 / 连续合约做不了历史……）。
    """
    info = parse(symbol)
    if not info.get('ok'):
        return {'ok': False, 'info': info, 'warnings': [],
                'hint': str(info.get('error') or '')}
    warnings: list[str] = []
    root = info['root']
    spec = spec_of(root)
    if not info.get('known') or spec is None:
        warnings.append(
            f'`{root}` 不在规格表里 → 交易所 / 币种 / 乘数用的是默认值'
            '（SMART / USD / 1），可能被 IB 拒；建议先在 IB 合约搜索里确认')
    if info.get('continuous'):
        warnings.append(
            '连续合约（没写月份）：用 `ContFuture`，**不含已到期合约**、'
            '也拿不到历史换月序列 → 回测/长历史请用具体月份')
    if spec and not info.get('continuous'):
        months = tuple(int(m) for m in (spec.get('months') or ()))
        if months and int(info.get('month') or 0) not in months:
            warnings.append(
                f'{root} 的月份循环是 {sorted(months)}，'
                f'{info.get("month")} 月不在里面 → IB 多半找不到这张合约')
    if not info.get('multiplier'):
        warnings.append('乘数为 0 / 缺失 → `Future(multiplier=…)` 可能被拒')
    exchanges = exchange_candidates(info.get('exchange'))
    return {'ok': True, 'info': info, 'warnings': warnings,
            'exchanges': exchanges,
            'hint': '放心 qualify ✓' if not warnings else '先看 warnings'}


def candidates(symbol: Any) -> list[dict[str, Any]]:
    """同一张合约的**候选版本**（交易所依次换）→ qualify 重试用 ✓"""
    info = parse(symbol)
    if not info.get('ok'):
        return []
    out: list[dict[str, Any]] = []
    for exchange in exchange_candidates(info.get('exchange')):
        variant = dict(info)
        variant['exchange'] = exchange
        out.append(variant)
    return out


def describe(symbol: Any) -> str:
    """`IB.ESZ2026` → `标普 500 期货 2026-12（CME · 乘数 50）`；解析不了 → 原样"""
    info = parse(symbol)
    if not info.get('ok'):
        return str(symbol or '')
    return (f'{info["name"]} {last_trade_text(info)}'
            f'（{info["exchange"]} · 乘数 {info["multiplier"]:g}）')
