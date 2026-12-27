"""合约清单 / 类型与交易所映射（搬自 miniqt，纯数据，无 Qt 依赖）。"""
from __future__ import annotations

import math
import re

#: 品种类型（miniqt `INS_CLASS_MAP` / `CONT_MAIN`）
DEFAULT_FUTURES_TYPES = [
    ('FUT', '期货'), ('CONT', '主连'), ('INDEX', '指数'),
    ('OPTION', '期权'), ('STOCK', '股票'), ('CONT_MAIN', '主力'),
]

#: 交易所（miniqt `EXCHANGE_ID_MAP`）
DEFAULT_EXCHANGES: dict[str, list[tuple]] = {
    'FUT': [
        ('CFFEX', '中金所'), ('SHFE', '上期所'), ('DCE', '大商所'),
        ('CZCE', '郑商所'), ('INE', '能源交易所(原油)'),
        ('GFEX', '广州期货交易所'),
    ],
    'CONT': [
        ('CFFEX', '中金所'), ('SHFE', '上期所'), ('DCE', '大商所'),
        ('CZCE', '郑商所'), ('INE', '能源交易所(原油)'),
        ('GFEX', '广州期货交易所'), ('KQD', '外盘主连'),
    ],
    'INDEX': [
        ('CFFEX', '中金所'), ('SHFE', '上期所'), ('DCE', '大商所'),
        ('CZCE', '郑商所'), ('INE', '能源交易所(原油)'),
    ],
    'CONT_MAIN': [
        ('CFFEX', '中金所'), ('SHFE', '上期所'), ('DCE', '大商所'),
        ('CZCE', '郑商所'), ('INE', '能源交易所(原油)'),
        ('GFEX', '广州期货交易所'),
    ],
    'STOCK': [('SSE', '上交所'), ('SZSE', '深交所'), ('HK', '港股'), ('US', '美股')],
    'OPTION': [
        ('CFFEX', '中金所'), ('SHFE', '上期所'), ('DCE', '大商所'),
        ('CZCE', '郑商所'), ('INE', '能源交易所(原油)'),
        ('GFEX', '广州期货交易所'),
        ('HK_SECURITY', '港股期权'), ('US_SECURITY', '美股期权'),
    ],
}

#: 表格列（与 `jslib/src/desk/quote-page.ts` 的 `QUOTE_COLUMNS` 对应）
ROW_FIELDS = (
    'symbol', 'name', 'last', 'bid_price1', 'bid_volume1', 'ask_price1',
    'ask_volume1', 'upper_limit', 'lower_limit', 'chg', 'chg_pct', 'volume',
    'open', 'high', 'low', 'pre_close', 'pre_settlement', 'quote_time',
    'price_tick', 'decimals', 'spark',
    # ★ 行级数据来源元数据（哪一路源 / 是否延迟）✓
    'source', 'delay',
)

# --------------------------------------------------------------- 分类（三级）
#: 市场（资产大类）—— 报价页第一排 chips，决定下面「类型」有哪些 ✓
CATEGORIES = (
    ('', '全部'),
    ('futures', '期货'),
    ('stocks', '股票'),
    ('crypto', '加密货币'),
    #: 全球市场（Yahoo：全球指数 / 外汇 / 期货 / 美债收益率 / 加密）✓
    ('global', '全球'),
)

#: 市场 → 类型 chips（`DEFAULT_FUTURES_TYPES` 是「全部」时的旧视图 ✓）
CATEGORY_TYPES: dict[str, list[tuple]] = {
    '': list(DEFAULT_FUTURES_TYPES),
    'futures': [('FUT', '期货'), ('CONT_MAIN', '主力'), ('CONT', '主连'),
                ('INDEX', '指数'), ('OPTION', '期权')],
    'stocks': [('STOCK', '股票')],
    'crypto': [('CRYPTO_SPOT', '现货'), ('CRYPTO_UM', 'U本位永续'),
               ('CRYPTO_CM', '币本位')],
    'global': [('GLOBAL_INDEX', '指数'), ('GLOBAL_FX', '外汇'),
               ('GLOBAL_FUT', '商品期货'), ('GLOBAL_RATE', '国债收益率'),
               ('GLOBAL_CRYPTO', '加密'),
               # ★ 实时外汇 / 贵金属（Swissquote BBO，走独立 `fx` 通道）✓
               ('FX_SPOT', '外汇现货（实时）'),
               # ★ MT5 券商行情（FX/指数/商品 CFD；走独立 `mt5` 通道）✓
               ('MT5_CFD', 'MT5（券商）'),
               # ★ IB（本机 Gateway；美股 / 港股 / 外汇）✓
               ('IB_MKT', 'IB（盈透）')],
}

#: 市场 + 类型 → 交易所 chips（只列**已接入**的；没装的适配器不显示 ✓）
CATEGORY_EXCHANGES: dict[str, dict[str, list[tuple]]] = {
    'crypto': {
        'CRYPTO_SPOT': [('BINANCE', '币安'), ('OKX', '欧易'),
                        ('BYBIT', 'Bybit')],
        'CRYPTO_UM': [('BINANCEUM', '币安U本位'), ('OKXSWAP', '欧易U本位'),
                      ('BYBITLIN', 'Bybit U本位')],
        'CRYPTO_CM': [('BINANCECM', '币安币本位')],
    },
    #: 全球行情只有一个来源（Yahoo，免费；延迟 15~30 分钟 ✓）
    'global': {
        'FX_SPOT': [('SWISSQUOTE', 'Swissquote')],
        'MT5_CFD': [('MT5', 'MetaTrader 5')],
        'IB_MKT': [('IB', 'Interactive Brokers')],
        'GLOBAL_INDEX': [('YAHOO', 'Yahoo')],
        'GLOBAL_FX': [('YAHOO', 'Yahoo')],
        'GLOBAL_FUT': [('YAHOO', 'Yahoo')],
        'GLOBAL_RATE': [('YAHOO', 'Yahoo')],
        'GLOBAL_CRYPTO': [('YAHOO', 'Yahoo')],
    },
}

#: 类型 → 市场（`''` = 旧行为：期货 + 股票混排 ✓）
MARKET_OF_TYPE = {
    'FUT': 'futures', 'CONT_MAIN': 'futures', 'CONT': 'futures',
    'INDEX': 'futures', 'OPTION': 'futures',
    'STOCK': 'stocks',
    'CRYPTO_SPOT': 'crypto', 'CRYPTO_UM': 'crypto', 'CRYPTO_CM': 'crypto',
    'GLOBAL_INDEX': 'global', 'GLOBAL_FX': 'global', 'GLOBAL_FUT': 'global',
    'GLOBAL_RATE': 'global', 'GLOBAL_CRYPTO': 'global',
    'FX_SPOT': 'global', 'MT5_CFD': 'global', 'IB_MKT': 'global',
}

#: 类型 → 中文（搜索结果 / chips ✓）
TYPE_LABELS = {
    'FUT': '期货', 'CONT_MAIN': '主力', 'CONT': '主连', 'INDEX': '指数',
    'OPTION': '期权', 'STOCK': '股票', 'ETF': '基金',
    'CRYPTO_SPOT': '现货', 'CRYPTO_UM': 'U本位永续', 'CRYPTO_CM': '币本位',
    'GLOBAL_INDEX': '全球指数', 'GLOBAL_FX': '外汇', 'GLOBAL_FUT': '商品期货',
    'GLOBAL_RATE': '国债收益率', 'GLOBAL_CRYPTO': '加密',
    'FX_SPOT': '外汇现货（实时）',
    'MT5_CFD': 'MT5（券商）',
    'IB_MKT': 'IB（盈透）',
}

#: 加密交易所代码前缀（`BINANCE.BTCUSDT` → 前缀 `BINANCE` ✓）
#:   `OKXSWAP` / `BYBITLIN` = 对应所的 U 本位永续 ✓
CRYPTO_EXCHANGES = ('BINANCE', 'BINANCEUM', 'BINANCECM',
                    'OKX', 'OKXSWAP', 'BYBIT', 'BYBITLIN', 'GATE')

#: 类型 → 行情源 kind（注册表：替代散落的 `if kind == 'stocks'` ✓）
TYPE_OWNER: dict[str, str] = {
    'FUT': 'futures', 'CONT_MAIN': 'futures', 'CONT': 'futures',
    'INDEX': 'futures', 'OPTION': 'futures',
    'STOCK': 'stocks', 'ETF': 'stocks',
    'CRYPTO_SPOT': 'crypto', 'CRYPTO_UM': 'crypto', 'CRYPTO_CM': 'crypto',
    'GLOBAL_INDEX': 'global', 'GLOBAL_FX': 'global', 'GLOBAL_FUT': 'global',
    'GLOBAL_RATE': 'global', 'GLOBAL_CRYPTO': 'global',
    'FX_SPOT': 'fx', 'MT5_CFD': 'mt5', 'IB_MKT': 'ib',
}

#: 代码前缀 → 行情源 kind（**先查表**，查不到才按大类猜 ✓）
PREFIX_OWNER: dict[str, str] = {
    'SSE': 'stocks', 'SZSE': 'stocks', 'BSE': 'stocks',
    'SH': 'stocks', 'SZ': 'stocks', 'HK': 'stocks', 'US': 'stocks',
    #: 全球市场（Yahoo）：`GLOBAL.SPX` / `GLOBAL.US10Y` / `GLOBAL.DXY` … ✓
    'GLOBAL': 'global',
    #: 实时外汇 / 贵金属（Swissquote BBO）：`FX.EURUSD` / `FX.XAUUSD` … ✓
    'FX': 'fx',
    #: MT5 券商行情：`MT5.EURUSD` / `MT5.US500` …（券商符号原名）✓
    'MT5': 'mt5',
    #: IB（Interactive Brokers）：`IB.AAPL` / `IB.EUR.USD` ✓
    'IB': 'ib',
    **{name: 'crypto' for name in CRYPTO_EXCHANGES},
}


def owner_of_type(ins_class: str) -> str:
    """类型 → 行情源 kind（未知类型当期货，与旧行为一致 ✓）"""
    return TYPE_OWNER.get(str(ins_class or '').upper(), 'futures')


def looks_crypto(symbol: str) -> bool:
    """`BINANCE.BTCUSDT` / `OKX.BTC-USDT` → 加密代码 ✓"""
    head = str(symbol or '').split('.')[0].upper()
    return head in CRYPTO_EXCHANGES


def owner_of(symbol: str) -> str:
    """代码 → 行情源 kind（`''` = 没有代码；未知前缀 → 期货 ✓）"""
    text = str(symbol or '').strip()
    if not text:
        return ''
    head = text.split('.')[0].upper()
    return PREFIX_OWNER.get(head, 'futures')


def split_symbol(symbol: str) -> tuple[str, str]:
    """`SHFE.rb2610` → (`SHFE`, `rb2610`)；无前缀 → (`''`, 原文) ✓"""
    text = str(symbol or '').strip()
    if not text:
        return '', ''
    head, sep, tail = text.partition('.')
    if sep and head.strip() and tail.strip():
        return head.strip().upper(), tail.strip()
    return '', text


def product_code(value: str) -> str:
    """合约 / 代码 → 品种段（`SHFE.rb2610` → `rb`；`DCE.l2609` → `l`）

    只做展示 / 建议用；**不要**自动当唯一别名（不同月份共享同一品种段）✓
    """
    _exchange, code = split_symbol(value)
    text = str(code or value or '').strip()
    if not text:
        return ''
    match = re.match(r'^([A-Za-z]+)', text)
    if match:
        return match.group(1).lower()
    return text.lower()


def types_for(category: str) -> list[tuple]:
    """市场 → 类型 chips（未知市场退回旧的全量清单 ✓）"""
    return list(CATEGORY_TYPES.get(str(category or ''))
                or DEFAULT_FUTURES_TYPES)


def exchanges_for(category: str, ins_class: str) -> list[tuple]:
    """市场 + 类型 → 交易所 chips（没有专门配置 → 用 `DEFAULT_EXCHANGES` ✓）"""
    table = CATEGORY_EXCHANGES.get(str(category or '')) or {}
    items = table.get(str(ins_class or ''))
    if items:
        return list(items)
    return list(DEFAULT_EXCHANGES.get(str(ins_class or '')) or [])


def decimals_from_tick(tick, default: int = 2) -> int:
    """最小变动价位 → 小数位（1 → 0 位、0.5 → 1 位、0.01 → 2 位 ✓）

    ⚠ 天勤刚连上时 `price_tick` 可能是 **NaN**（还没收到数据）→
    `round(nan)` 会抛 `ValueError: cannot convert float NaN to integer`
    （用户实测「刷新失败」✗）→ 这里先挡掉 NaN / inf ✓
    """
    try:
        value = abs(float(tick))
    except (TypeError, ValueError):
        return default
    if not math.isfinite(value) or value <= 0:
        return default
    for digits in range(7):
        scaled = value * (10 ** digits)
        if abs(scaled - round(scaled)) < 1e-9:
            return digits
    return 6


def is_tradeable(symbol: str) -> bool:
    """这个合约**能不能下单**（主连 / 指数只是行情，不能交易 ✓）

    天勤里 `KQ.m@…`（主连）/ `KQ.i@…`（指数）是「虚拟合约」，
    `TqAccount` 对它们做 `get_position` / `insert_order` / `TargetPosTask`
    会**卡住或报错**（实盘用户实测：主连图表一打开整个终端就没数据 ✗）。
    所以交易相关的调用一律先过这一关 ✓
    """
    text = str(symbol or '').upper()
    if not text:
        return False
    return not text.startswith('KQ.')


def known_exchanges() -> set:
    """已知交易所前缀（`SHFE` / `DCE` / `SSE` / `BINANCE` …；缓存校验用 ✓）"""
    names = {str(key).upper() for key in DEFAULT_EXCHANGES}
    for items in DEFAULT_EXCHANGES.values():
        names.update(str(key).upper() for key, _ in items)
    for table in CATEGORY_EXCHANGES.values():
        for items in table.values():
            names.update(str(key).upper() for key, _ in items)
    names.update(CRYPTO_EXCHANGES)
    names.update({'SSE', 'SZSE', 'BSE', 'HKEX', 'NASDAQ', 'NYSE', 'AMEX'})
    return names


def chips(items):
    """``[(key, label), …]`` → ``[{'key':…, 'label':…}, …]``（给 JS 用 ✓）"""
    return [{'key': str(key), 'label': str(label)} for key, label in items]


def row(**values) -> dict:
    """只保留已知字段（多余的丢掉，缺失的补 None ✓）"""
    """只保留已知字段（多余的丢掉，缺失的补 None ✓）"""
    return {field: values.get(field) for field in ROW_FIELDS}


def quote_row(symbol: str, name: str, quote, *, spark=None,
              shift_hours: int = 0) -> dict:
    """天勤 / ``StockApi`` 的 quote → 报价表一行（涨跌用昨结算算，同 miniqt ✓）

    ⚠ ``Quote.datetime`` 是**北京时间字符串**（tqsdk 文档：
    “行情从交易所发出的时间(北京时间)”），而 ``KLine.datetime`` 才是
    UTC 纳秒。以前两边都按 +8 平移 → 「行情更新时间」比实际**晚 8 小时**
    （用户看到 18:42 的行情显示成 02:42，误以为数据是隔夜缓存 ✗）。
    """
    last = _num(getattr(quote, 'last_price', None))
    pre_settle = _num(getattr(quote, 'pre_settlement', None))
    pre_close = _num(getattr(quote, 'pre_close', None))
    base = pre_settle if pre_settle else pre_close
    chg = (last - base) if (last is not None and base) else None
    chg_pct = (chg / base * 100.0) if (chg is not None and base) else None
    return row(
        symbol=symbol, name=name or getattr(quote, 'name', '') or '',
        last=last,
        bid_price1=_num(getattr(quote, 'bid_price1', None)),
        bid_volume1=_num(getattr(quote, 'bid_volume1', None)),
        ask_price1=_num(getattr(quote, 'ask_price1', None)),
        ask_volume1=_num(getattr(quote, 'ask_volume1', None)),
        upper_limit=_num(getattr(quote, 'upper_limit', None)),
        lower_limit=_num(getattr(quote, 'lower_limit', None)),
        chg=chg, chg_pct=chg_pct,
        volume=_num(getattr(quote, 'volume', None)),
        open=_num(getattr(quote, 'open', None)),
        high=_num(getattr(quote, 'highest', None)),
        low=_num(getattr(quote, 'lowest', None)),
        pre_close=pre_close, pre_settlement=pre_settle,
        quote_time=_clock(getattr(quote, 'datetime', ''), shift_hours),
        price_tick=_num(getattr(quote, 'price_tick', None)),
        decimals=decimals_from_tick(getattr(quote, 'price_tick', None)),
        spark=spark,
    )


def _num(value):
    """安全转 float：``None`` / 非法 / **NaN / inf** → ``None`` ✓

    天勤的占位行情（开盘前 / 未订阅）里 ``last_price`` 是 **NaN**；
    以前直接透传 → JSON 里出现 ``NaN``，前端表格就显示字面量
    「NaN」（miniqt 是空单元格 → 用户以为 desk 数据全坏了 ✗）。
    """
    try:
        number = None if value is None else float(value)
    except (TypeError, ValueError):
        return None
    if number is None or not math.isfinite(number):
        return None
    return number


def _clock(value, shift_hours: int = 0) -> str:
    """天勤 ``datetime``（UTC）→ 本地 ``HH:MM:SS``（默认不平移 ✓）"""
    text = str(value or '').strip()
    if not text:
        return ''
    if shift_hours:
        try:
            import datetime as _dt

            stamp = _dt.datetime.fromisoformat(text.replace('Z', ''))
            stamp = stamp + _dt.timedelta(hours=int(shift_hours))
            return stamp.strftime('%H:%M:%S')
        except Exception:                                        # noqa
            pass
    # 有微秒时 `text[-8:]` 会变成 "0.123456" ✗ → 先去掉小数部分 ✓
    head = text.split('.')[0]
    clock = head[-8:]
    # 占位行情的时间可能是 0 / nan → 不要显示成乱码 ✓
    return clock if clock[:2].isdigit() else ''
