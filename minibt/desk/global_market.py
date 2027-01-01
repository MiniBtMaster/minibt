# -*- coding: utf-8 -*-
"""全球市场行情（Yahoo Finance）：全球指数 / 外汇 / 期货 / 国债收益率 / 加密 ✓

★ 只做 **免费、无需 API key / 无需本地网关** 的 Yahoo：
  * ``v8/finance/chart/{symbol}?range=..&interval=..`` → K 线 + 元数据；
  * ``v8/finance/spark?symbols=a,b,c&range=1d&interval=5m`` → **批量报价**
    （顺带带回日内收盘序列 → 首页迷你走势零额外请求 ✓）。

⚠ **不是实时行情**：Yahoo 分钟线延迟约 15~30 分钟，日线要等收盘后约 4 小时才定稿。
   所以 `LIVE_STATE = 'delayed'` / `PUBLISH_DELAY = 'PT30M'` 写在这里，首页与
   文档都要标「延迟」——**不要**在 UI / 文案里说成「实时」✗

⚠ 本轮**不做**（用户 2026-12-25 明确排队在外）：Dukascopy（FX/贵金属实时）、
   MT5、IB 等本地网关源 → 以后需要时另开 `FxFeed` / `Mt5Feed` 适配器 ✓

结构照 `CryptoFeed`（desk 的网络铁律）：
  * **一个后台 daemon 线程**跑全部 HTTP（`desk-global`）；
  * 主线程的 `quotes()` / `klines()` / `spec()` / `contracts()` **只读内存缓存**，
    未命中就 `wake()` 后台补 → 立刻返回（切筛选 / 开图不卡 ✓）；
  * 只拉「全球面板 + 首页自选 + 报价页可见 + 正在画图」的代码，不整表轮询 ✓。
"""
from __future__ import annotations

import http.cookiejar
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from types import SimpleNamespace
from typing import Any

from . import symbols as _symbols
from .feeds import BaseFeed, desk_print, transform_ohlc_frame
from .rate_limit import RequestGate

#: desk 代码前缀（全球品种一律 `GLOBAL.<短码>` ✓）
GLOBAL_PREFIX = 'GLOBAL'

#: ★ Yahoo 现在没 cookie + crumb 就回 **403**（返回一张中文 HTML 页，不是 JSON）——
#:   2026-12-25 本机实测：`query1/query2` 都是 403 → 全球面板全空 ✗
#:   要点（与 Talyx 的 `_crumb` 同款）：先访问 `fc.yahoo.com` 拿 A1/A3 cookie，
#:   再用它取 `v1/test/getcrumb` 的短串，之后每个查询带 `&crumb=<短串>` ✓
COOKIE_URL = 'https://fc.yahoo.com/'
CRUMB_URL = 'https://query1.finance.yahoo.com/v1/test/getcrumb'
#: crumb 有效期（Yahoo 一般 1 小时；30 分钟就换一次，别等它过期才 403 ✓）
CRUMB_TTL = 1800.0
_CRUMB_LOCK = threading.RLock()
_CRUMB: dict[str, Any] = {'crumb': '', 'opener': None, 'proxy': '', 'at': 0.0}

#: Yahoo 端点（`chart` 取 K 线 / 元数据，`spark` 批量报价 ✓）
CHART_URL = 'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}'
SPARK_URL = 'https://query1.finance.yahoo.com/v8/finance/spark'

#: Yahoo 会挡空 UA（→ 429）→ 固定一个浏览器 UA ✓
USER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36')

#: 数据新鲜度（给 UI / 文档用：Yahoo 分钟线 15~30 分钟，日线收盘后 ~4 小时 ✓）
LIVE_STATE = 'delayed'
PUBLISH_DELAY = 'PT30M'

#: 品种目录：desk 代码 → Yahoo 代码 / 显示名 / 类型 / 最小变动价位
INSTRUMENTS: dict[str, dict[str, Any]] = {
    # ---------------------------------------------------------------- 指数
    'GLOBAL.SPX': {'yahoo': '^GSPC', 'name': 'S&P 500',
                   'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.NDX': {'yahoo': '^NDX', 'name': 'Nasdaq 100',
                   'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.DJI': {'yahoo': '^DJI', 'name': 'Dow Jones',
                   'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.RUT': {'yahoo': '^RUT', 'name': 'Russell 2000',
                   'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.VIX': {'yahoo': '^VIX', 'name': 'CBOE VIX',
                   'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.HSI': {'yahoo': '^HSI', 'name': 'Hang Seng',
                   'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.N225': {'yahoo': '^N225', 'name': 'Nikkei 225',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.DAX': {'yahoo': '^GDAXI', 'name': 'DAX',
                   'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.FTSE': {'yahoo': '^FTSE', 'name': 'FTSE 100',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.SX5E': {'yahoo': '^STOXX50E', 'name': 'Euro Stoxx 50',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.SSEC': {'yahoo': '000001.SS', 'name': 'SSE Composite',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    # ---- 2026-12-25 补齐（逐个实测可用；`^HSTECH` Yahoo 404 → 不加）----
    'GLOBAL.TWII': {'yahoo': '^TWII', 'name': 'TAIEX (Taiwan)',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.KS11': {'yahoo': '^KS11', 'name': 'KOSPI',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.KS200': {'yahoo': '^KS200', 'name': 'KOSPI 200',
                     'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.AXJO': {'yahoo': '^AXJO', 'name': 'S&P/ASX 200',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.STI': {'yahoo': '^STI', 'name': 'Straits Times',
                   'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.KLSE': {'yahoo': '^KLSE', 'name': 'FTSE Bursa Malaysia KLCI',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.JKSE': {'yahoo': '^JKSE', 'name': 'IDX Composite (Jakarta)',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.NSEI': {'yahoo': '^NSEI', 'name': 'NIFTY 50',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.BSESN': {'yahoo': '^BSESN', 'name': 'BSE SENSEX',
                     'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.BVSP': {'yahoo': '^BVSP', 'name': 'Bovespa (Brazil)',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.MXX': {'yahoo': '^MXX', 'name': 'IPC Mexico',
                   'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.GSPTSE': {'yahoo': '^GSPTSE', 'name': 'S&P/TSX (Canada)',
                      'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.SSMI': {'yahoo': '^SSMI', 'name': 'SMI (Swiss)',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.AEX': {'yahoo': '^AEX', 'name': 'AEX (Netherlands)',
                   'type': 'GLOBAL_INDEX', 'tick': 0.01},
    'GLOBAL.IBEX': {'yahoo': '^IBEX', 'name': 'IBEX 35 (Spain)',
                    'type': 'GLOBAL_INDEX', 'tick': 0.01},
    # ---- 2026-12-25：费城半导体指数（台股 `GLOBAL.TWII` 已经在上面的亚太区）----
    'GLOBAL.SOX': {'yahoo': '^SOX', 'name': 'PHLX Semiconductor',
                   'type': 'GLOBAL_INDEX', 'tick': 0.01},
    # ------------------------------------------------------------ 国债收益率
    'GLOBAL.US3M': {'yahoo': '^IRX', 'name': 'US 3M T-Bill', 'unit': '%',
                    'type': 'GLOBAL_RATE', 'tick': 0.01},
    # ★ 2Y 用 `2YY=F`（Yahoo 的美债 2 年期收益率期货；`^UST2Y` 404）。
    #   spark 里只有价格、没有收盘序列 → 迷你走势为空（正常）✓
    'GLOBAL.US2Y': {'yahoo': '2YY=F', 'name': 'US 2Y Yield', 'unit': '%',
                    'type': 'GLOBAL_RATE', 'tick': 0.01},
    'GLOBAL.US5Y': {'yahoo': '^FVX', 'name': 'US 5Y Treasury', 'unit': '%',
                    'type': 'GLOBAL_RATE', 'tick': 0.01},
    'GLOBAL.US10Y': {'yahoo': '^TNX', 'name': 'US 10Y Treasury', 'unit': '%',
                     'type': 'GLOBAL_RATE', 'tick': 0.01},
    'GLOBAL.US30Y': {'yahoo': '^TYX', 'name': 'US 30Y Treasury', 'unit': '%',
                     'type': 'GLOBAL_RATE', 'tick': 0.01},
    # ------------------------------------------------------------------ 外汇
    'GLOBAL.DXY': {'yahoo': 'DX-Y.NYB', 'name': 'US Dollar Index',
                   'type': 'GLOBAL_FX', 'tick': 0.01},
    'GLOBAL.EURUSD': {'yahoo': 'EURUSD=X', 'name': 'EUR/USD',
                      'type': 'GLOBAL_FX', 'tick': 0.0001},
    'GLOBAL.USDJPY': {'yahoo': 'USDJPY=X', 'name': 'USD/JPY',
                      'type': 'GLOBAL_FX', 'tick': 0.01},
    'GLOBAL.GBPUSD': {'yahoo': 'GBPUSD=X', 'name': 'GBP/USD',
                      'type': 'GLOBAL_FX', 'tick': 0.0001},
    'GLOBAL.USDCNY': {'yahoo': 'USDCNY=X', 'name': 'USD/CNY',
                      'type': 'GLOBAL_FX', 'tick': 0.0001},
    # ---- 2026-12-25：`FX.*`（Swissquote 实时）的历史/昨收用这些 ✓ ----
    'GLOBAL.USDCHF': {'yahoo': 'USDCHF=X', 'name': 'USD/CHF',
                      'type': 'GLOBAL_FX', 'tick': 0.0001},
    'GLOBAL.USDCAD': {'yahoo': 'USDCAD=X', 'name': 'USD/CAD',
                      'type': 'GLOBAL_FX', 'tick': 0.0001},
    'GLOBAL.AUDUSD': {'yahoo': 'AUDUSD=X', 'name': 'AUD/USD',
                      'type': 'GLOBAL_FX', 'tick': 0.0001},
    'GLOBAL.NZDUSD': {'yahoo': 'NZDUSD=X', 'name': 'NZD/USD',
                      'type': 'GLOBAL_FX', 'tick': 0.0001},
    'GLOBAL.USDCNH': {'yahoo': 'USDCNH=X', 'name': 'USD/CNH',
                      'type': 'GLOBAL_FX', 'tick': 0.0001},
    'GLOBAL.USDSGD': {'yahoo': 'USDSGD=X', 'name': 'USD/SGD',
                      'type': 'GLOBAL_FX', 'tick': 0.0001},
    'GLOBAL.USDHKD': {'yahoo': 'USDHKD=X', 'name': 'USD/HKD',
                      'type': 'GLOBAL_FX', 'tick': 0.0001},
    'GLOBAL.EURJPY': {'yahoo': 'EURJPY=X', 'name': 'EUR/JPY',
                      'type': 'GLOBAL_FX', 'tick': 0.01},
    'GLOBAL.GBPJPY': {'yahoo': 'GBPJPY=X', 'name': 'GBP/JPY',
                      'type': 'GLOBAL_FX', 'tick': 0.01},
    'GLOBAL.AUDJPY': {'yahoo': 'AUDJPY=X', 'name': 'AUD/JPY',
                      'type': 'GLOBAL_FX', 'tick': 0.01},
    'GLOBAL.EURGBP': {'yahoo': 'EURGBP=X', 'name': 'EUR/GBP',
                      'type': 'GLOBAL_FX', 'tick': 0.0001},
    'GLOBAL.EURCHF': {'yahoo': 'EURCHF=X', 'name': 'EUR/CHF',
                      'type': 'GLOBAL_FX', 'tick': 0.0001},
    # -------------------------------------------------------------- 商品期货
    'GLOBAL.CL': {'yahoo': 'CL=F', 'name': 'WTI Crude Oil',
                  'type': 'GLOBAL_FUT', 'tick': 0.01},
    'GLOBAL.BZ': {'yahoo': 'BZ=F', 'name': 'Brent Crude Oil',
                  'type': 'GLOBAL_FUT', 'tick': 0.01},
    'GLOBAL.GC': {'yahoo': 'GC=F', 'name': 'Gold Futures',
                  'type': 'GLOBAL_FUT', 'tick': 0.1},
    'GLOBAL.SI': {'yahoo': 'SI=F', 'name': 'Silver Futures',
                  'type': 'GLOBAL_FUT', 'tick': 0.005},
    'GLOBAL.HG': {'yahoo': 'HG=F', 'name': 'Copper Futures',
                  'type': 'GLOBAL_FUT', 'tick': 0.0005},
    'GLOBAL.NG': {'yahoo': 'NG=F', 'name': 'Natural Gas',
                  'type': 'GLOBAL_FUT', 'tick': 0.001},
    'GLOBAL.PL': {'yahoo': 'PL=F', 'name': 'Platinum Futures',
                  'type': 'GLOBAL_FUT', 'tick': 0.1},
    'GLOBAL.PA': {'yahoo': 'PA=F', 'name': 'Palladium Futures',
                  'type': 'GLOBAL_FUT', 'tick': 0.01},
    'GLOBAL.ZC': {'yahoo': 'ZC=F', 'name': 'Corn Futures',
                  'type': 'GLOBAL_FUT', 'tick': 0.01},
    'GLOBAL.ZS': {'yahoo': 'ZS=F', 'name': 'Soybean Futures',
                  'type': 'GLOBAL_FUT', 'tick': 0.01},
    'GLOBAL.ZW': {'yahoo': 'ZW=F', 'name': 'Wheat Futures',
                  'type': 'GLOBAL_FUT', 'tick': 0.01},
    'GLOBAL.KC': {'yahoo': 'KC=F', 'name': 'Coffee Futures',
                  'type': 'GLOBAL_FUT', 'tick': 0.01},
    'GLOBAL.SB': {'yahoo': 'SB=F', 'name': 'Sugar #11 Futures',
                  'type': 'GLOBAL_FUT', 'tick': 0.01},
    'GLOBAL.CT': {'yahoo': 'CT=F', 'name': 'Cotton Futures',
                  'type': 'GLOBAL_FUT', 'tick': 0.01},
    # ------------------------------------------------------------------ 加密
    'GLOBAL.BTC': {'yahoo': 'BTC-USD', 'name': 'Bitcoin',
                   'type': 'GLOBAL_CRYPTO', 'tick': 0.01},
    'GLOBAL.ETH': {'yahoo': 'ETH-USD', 'name': 'Ethereum',
                   'type': 'GLOBAL_CRYPTO', 'tick': 0.01},
}

#: 中文别名（搜索用：输入「美债 / 标普 / 恒指 / 黄金」都能找到 ✓）
CN_NAMES: dict[str, str] = {
    'GLOBAL.SPX': '标普500 美股大盘',
    'GLOBAL.NDX': '纳斯达克100 纳指',
    'GLOBAL.DJI': '道琼斯 道指',
    'GLOBAL.RUT': '罗素2000 小盘股',
    'GLOBAL.VIX': '恐慌指数 波动率',
    'GLOBAL.HSI': '恒生指数 恒指 港股',
    'GLOBAL.N225': '日经225 日本股市',
    'GLOBAL.DAX': '德国DAX 德股',
    'GLOBAL.FTSE': '富时100 英国股市',
    'GLOBAL.SX5E': '欧洲斯托克50 欧股',
    'GLOBAL.SSEC': '上证指数 上证综指 A股',
    'GLOBAL.US3M': '美债3个月 短期国债 收益率',
    'GLOBAL.US5Y': '美债5年 中期国债 收益率',
    'GLOBAL.US10Y': '美债10年 十年期 收益率',
    'GLOBAL.US30Y': '美债30年 长期国债 收益率',
    'GLOBAL.DXY': '美元指数 美元',
    'GLOBAL.EURUSD': '欧元美元 欧元',
    'GLOBAL.USDJPY': '美元日元 日元',
    'GLOBAL.GBPUSD': '英镑美元 英镑',
    'GLOBAL.USDCNY': '美元人民币 人民币 汇率',
    'GLOBAL.CL': 'WTI原油 美国原油 油价',
    'GLOBAL.BZ': '布伦特原油 油价',
    'GLOBAL.GC': '黄金 金价 纽约金',
    'GLOBAL.SI': '白银 银价',
    'GLOBAL.HG': '铜 伦铜 纽约铜',
    'GLOBAL.NG': '天然气 气价',
    'GLOBAL.USDCHF': '美元瑞郎 瑞郎',
    'GLOBAL.USDCAD': '美元加元 加元',
    'GLOBAL.AUDUSD': '澳元美元 澳元',
    'GLOBAL.NZDUSD': '纽元美元 纽元',
    'GLOBAL.USDCNH': '美元离岸人民币 人民币',
    'GLOBAL.USDSGD': '美元新加坡元 新元',
    'GLOBAL.USDHKD': '美元港币 港币',
    'GLOBAL.EURJPY': '欧元日元',
    'GLOBAL.GBPJPY': '英镑日元',
    'GLOBAL.AUDJPY': '澳元日元',
    'GLOBAL.EURGBP': '欧元英镑',
    'GLOBAL.EURCHF': '欧元瑞郎',
    'GLOBAL.BTC': '比特币 大饼',
    'GLOBAL.ETH': '以太坊 以太',
    # ---- 2026-12-25 补齐 ----
    'GLOBAL.TWII': '台股 台湾加权 台湾指数',
    'GLOBAL.SOX': '费半 费城半导体 半导体指数 SOX',
    'GLOBAL.KS11': '韩国综合指数 韩综 KOSPI',
    'GLOBAL.KS200': '韩国 KOSPI200',
    'GLOBAL.AXJO': '澳洲 澳大利亚 ASX200',
    'GLOBAL.STI': '新加坡 海峡时报 海指',
    'GLOBAL.KLSE': '马来西亚 KLCI',
    'GLOBAL.JKSE': '印尼 雅加达 综合指数',
    'GLOBAL.NSEI': '印度 NIFTY50',
    'GLOBAL.BSESN': '印度 SENSEX 孟买',
    'GLOBAL.BVSP': '巴西 圣保罗 IBOVESPA',
    'GLOBAL.MXX': '墨西哥 IPC',
    'GLOBAL.GSPTSE': '加拿大 多伦多 TSX',
    'GLOBAL.SSMI': '瑞士 SMI',
    'GLOBAL.AEX': '荷兰 AEX',
    'GLOBAL.IBEX': '西班牙 IBEX35',
    'GLOBAL.US2Y': '美债2年 两年期 短期国债 收益率',
    'GLOBAL.PL': '铂 铂金',
    'GLOBAL.PA': '钯 钯金',
    'GLOBAL.ZC': '玉米 美玉米',
    'GLOBAL.ZS': '大豆 美豆',
    'GLOBAL.ZW': '小麦 芝加哥小麦',
    'GLOBAL.KC': '咖啡 阿拉比卡',
    'GLOBAL.SB': '糖 原糖 白糖',
    'GLOBAL.CT': '棉花 美棉',
}

#: 首页「全球市场」面板：分组 → desk 代码（顺序即显示顺序 ✓）
GLOBAL_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ('美洲指数', ('GLOBAL.SPX', 'GLOBAL.NDX', 'GLOBAL.DJI', 'GLOBAL.RUT',
                  'GLOBAL.GSPTSE', 'GLOBAL.BVSP')),
    ('亚太指数', ('GLOBAL.HSI', 'GLOBAL.N225', 'GLOBAL.SSEC',
                  'GLOBAL.TWII', 'GLOBAL.KS11', 'GLOBAL.AXJO')),
    ('欧洲指数', ('GLOBAL.DAX', 'GLOBAL.FTSE', 'GLOBAL.SX5E',
                  'GLOBAL.SSMI', 'GLOBAL.AEX', 'GLOBAL.IBEX')),
    ('波动率', ('GLOBAL.VIX',)),
    ('美债收益率', ('GLOBAL.US3M', 'GLOBAL.US2Y', 'GLOBAL.US5Y',
                    'GLOBAL.US10Y', 'GLOBAL.US30Y')),
    ('外汇', ('GLOBAL.DXY', 'GLOBAL.EURUSD', 'GLOBAL.USDJPY',
              'GLOBAL.GBPUSD', 'GLOBAL.USDCNY')),
    ('商品', ('GLOBAL.CL', 'GLOBAL.BZ', 'GLOBAL.GC', 'GLOBAL.SI',
              'GLOBAL.HG', 'GLOBAL.NG', 'GLOBAL.PL', 'GLOBAL.PA')),
    ('加密', ('GLOBAL.BTC', 'GLOBAL.ETH')),
)

#: 只进「目录」（搜索 / 报价页 / `GLOBAL.<ticker>` 直通）但**不上首页面板**的品种
#: —— 面板要克制（39 条已经不少了），这些照样能搜能画 ✓
PANEL_OMIT: tuple[str, ...] = ('GLOBAL.KS200', 'GLOBAL.STI', 'GLOBAL.KLSE',
                               'GLOBAL.JKSE', 'GLOBAL.NSEI', 'GLOBAL.BSESN',
                               'GLOBAL.MXX', 'GLOBAL.ZC', 'GLOBAL.ZS',
                               'GLOBAL.ZW', 'GLOBAL.KC', 'GLOBAL.SB',
                               'GLOBAL.CT')

#: 分组英文名（desk 支持中英切换 → 前端按语言选 ✓）
GROUP_NAMES_EN: dict[str, str] = {
    '美洲指数': 'Americas',
    '亚太指数': 'Asia-Pacific',
    '欧洲指数': 'Europe',
    '波动率': 'Volatility',
    '美债收益率': 'US Treasuries',
    '外汇': 'FX',
    '商品': 'Commodities',
    '加密': 'Crypto',
}

#: 周期（秒）→ Yahoo `(range, interval)`（2026-12-25 实测可用组合 ✓）
CYCLE_RANGE: dict[int, tuple[str, str]] = {
    60: ('5d', '1m'),
    300: ('1mo', '5m'),
    900: ('1mo', '15m'),
    1800: ('1mo', '30m'),
    3600: ('1y', '1h'),
    86400: ('5y', '1d'),
    604800: ('10y', '1wk'),
    2592000: ('max', '1mo'),
}

#: 其它周期 → 先取更细的可用周期，再由 `_resample()` 合成 ✓
RESAMPLE_FROM: dict[int, int] = {
    1: 60, 5: 60, 15: 60, 30: 60, 180: 300, 2700: 3600, 7200: 3600,
    14400: 3600, 172800: 86400, 259200: 86400,
}

#: 本源支持的全部周期（`CYCLE_RANGE` 直接取 + `RESAMPLE_FROM` 重采样合成）✓
SUPPORTED_CYCLES: tuple[int, ...] = tuple(
    sorted(set(CYCLE_RANGE) | set(RESAMPLE_FROM)))

#: 报价刷新间隔（秒）—— Yahoo 本身延迟 15~30 分钟，20 秒已够勤 ✓
QUOTE_TTL = 20.0
#: K 线刷新间隔（秒）
KLINE_TTL = 30.0
#: 单次 spark 批量几个代码（太长 Yahoo 会 414 ✓）
SPARK_CHUNK = 20
#: 单个周期最多缓存多少根
MAX_BARS = 5000
#: 磁盘缓存：首屏先显示上次的报价（再去后台刷新 ✓）
CACHE_FILE = os.path.join(os.path.expanduser('~'), '.minibt',
                          'global_cache.json')
CACHE_TTL = 12 * 3600.0

#: ★ K 线磁盘缓存（重启不用重拉；也给 `export_dataset()` 当现成缓存 ✓）
KLINES_DIR = os.path.join(os.path.expanduser('~'), '.minibt',
                          'global_klines')
#: 磁盘上的 K 线多久算过期（天；过期直接重拉，文件原地覆盖 ✓）
KLINE_DISK_TTL = 30 * 24 * 3600.0
#: 最多留多少个 K 线缓存文件（超了删最旧的 ✓）
KLINE_DISK_FILES = 200
#: 导出本地数据集的目录（minibt 本地数据集 = `~/.minibt/datas/*.csv` ✓）
DATAS_DIR = os.path.join(os.path.expanduser('~'), '.minibt', 'datas')


def unadjust_enabled() -> bool:
    """是否把 Yahoo 的**复权价**反算回**原始价**（默认：是）✓

    * 默认 = 原始价（与交易所一致；回测 / 导出 CSV / 对照盘面都对 ✓）
    * 代价：**拆股当天**会看到真实存在的缺口（NVDA 10:1 → -90%）
    * 想图表平滑 → `MINIBT_DESK_GLOBAL_ADJUST=1` 用 Yahoo 的复权价 ✓
    """
    return str(os.environ.get('MINIBT_DESK_GLOBAL_ADJUST')
               or '').strip().lower() not in ('1', 'true', 'yes', 'on')

#: 周期（秒）→ 名字里用的短标签（导出文件名用 ✓）
CYCLE_LABELS: dict[int, str] = {
    60: '1m', 180: '3m', 300: '5m', 900: '15m', 1800: '30m', 3600: '1h',
    7200: '2h', 14400: '4h', 86400: '1d', 604800: '1w', 2592000: '1M',
}


def cycle_label(cycle: int) -> str:
    """周期（秒）→ 短标签（`86400` → `1d`；不认识的 → `86400s`）✓"""
    try:
        value = int(cycle)
    except (TypeError, ValueError):
        return '60s'
    if value in CYCLE_LABELS:
        return CYCLE_LABELS[value]
    base = int(RESAMPLE_FROM.get(value, 0) or 0)
    if base and base in CYCLE_LABELS:
        return f'{CYCLE_LABELS[base]}_x{value // base}'
    return f'{value}s'


#: ★ 股票类前缀 → Yahoo 后缀：**没有富途 OpenD 时的免费兜底**（延迟 15~30 分钟）✓
#:   用户 2026-12-25：「美股 / 港股没有免费 key 源」是差距表里最大的一项 →
#:   Yahoo 本来就有这些代码，同一套 chart / spark 就能顶 ✓
_YAHOO_SUFFIX: dict[str, str] = {
    'US': '', 'NASDAQ': '', 'NYSE': '', 'AMEX': '',
    'HK': '.HK', 'HKEX': '.HK',
    'TSE': '.T', 'JPX': '.T', 'TYO': '.T',
    'LSE': '.L', 'XLON': '.L',
    'XETRA': '.DE', 'FSE': '.DE',
    'EPA': '.PA', 'AMS': '.AS', 'SIX': '.SW', 'BME': '.MC',
    'SSE': '.SS', 'SH': '.SS', 'SZSE': '.SZ', 'SZ': '.SZ',
    'TW': '.TW', 'TWSE': '.TW', 'KRX': '.KS',
}


def yahoo_symbol(symbol: str) -> str:
    """desk 代码 → Yahoo 代码（不在目录里 → `GLOBAL.` 后面当 Yahoo 代码 ✓）"""
    text = str(symbol or '').strip()
    item = INSTRUMENTS.get(text) or INSTRUMENTS.get(text.upper())
    if item:
        return str(item['yahoo'])
    head, sep, tail = text.partition('.')
    prefix = head.upper()
    if prefix == GLOBAL_PREFIX and tail:
        return tail
    if sep and tail.strip() and prefix in _YAHOO_SUFFIX:
        code = tail.strip().upper()
        suffix = _YAHOO_SUFFIX[prefix]
        if not suffix:
            # 美股：`BRK.B` → `BRK-B`（Yahoo 用连字符 ✓）
            return code.replace('.', '-')
        if suffix == '.HK' and code.isdigit():
            # 港股：`HK.00700`（5 位 HKEX 代码）→ `0700.HK`（Yahoo 用 4 位）✓
            return f'{str(int(code)).zfill(4)}.HK'
        return code + suffix
    return text


def is_yahoo_any(symbol: str) -> bool:
    """这个代码能不能交给全球（Yahoo）源 ✓

    `GLOBAL.*` + 股票类前缀（`US.AAPL` / `HK.00700` / `TSE.7203` / `LSE.VOD` …）
    —— 富途 OpenD 没连时由 `pick_feed()` 兜底路由到全球源 ✓
    """
    if is_global(symbol):
        return True
    head, sep, tail = str(symbol or '').strip().partition('.')
    if not sep or not tail.strip():
        return False
    return head.upper() in _YAHOO_SUFFIX


#: 全球类型 → 中文（搜索结果 / 筛选用 ✓）
GLOBAL_TYPE_LABELS: dict[str, str] = {
    'GLOBAL_INDEX': '全球指数', 'GLOBAL_FX': '外汇', 'GLOBAL_FUT': '商品期货',
    'GLOBAL_RATE': '国债收益率', 'GLOBAL_CRYPTO': '加密',
}


def catalog_rows() -> list[dict[str, Any]]:
    """全球品种目录 → 搜索索引行（静态、**不发网络** ✓）

    字段与 `symbol_index` 的行一致：`{symbol, name, exchange, type, market,
    type_label}` → 搜索框里输入 `spx` / `s&p` / `美债` 都能搜到 ✓
    """
    out: list[dict[str, Any]] = []
    for symbol, item in INSTRUMENTS.items():
        kind = str(item.get('type') or '')
        alias = str(CN_NAMES.get(symbol) or '')
        out.append({
            'symbol': symbol,
            'name': str(item.get('name') or ''),
            'exchange': 'YAHOO',
            'type': kind,
            'market': 'global',
            'type_label': GLOBAL_TYPE_LABELS.get(kind, kind),
            # ★ 搜索关键字（中英别名）→ `symbol_index._score()` 会一起匹配 ✓
            'keywords': (alias + ' ' + str(item.get('name') or '')).strip(),
        })
    return out


def is_global(symbol: str) -> bool:
    """是不是全球品种（`GLOBAL.*` ✓）"""
    return str(symbol or '').strip().upper().startswith(GLOBAL_PREFIX + '.')


def _finite(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float('inf'), float('-inf')):
        return None
    return number


class GlobalHttpError(RuntimeError):
    """Yahoo HTTP 失败（``status``：0 = 网络层 / 404 = 代码不存在 / 429 = 被限流）"""

    def __init__(self, status: int, url: str, body: str = '') -> None:
        super().__init__(f'HTTP {status} {url} {str(body)[:160]}')
        self.status = int(status)
        self.url = str(url)
        self.body = str(body or '')


def proxy_of(explicit: str = '') -> str:
    """代理地址（显式 → GLOBAL → CRYPTO → HTTPS_PROXY → HTTP_PROXY）✓

    ★ 国内直连 `query1.finance.yahoo.com` 基本不通 → 没有代理全球面板就是空的 ✗
    """
    for key in ('MINIBT_DESK_GLOBAL_PROXY', 'MINIBT_DESK_CRYPTO_PROXY',
                'HTTPS_PROXY', 'https_proxy', 'HTTP_PROXY', 'http_proxy'):
        if explicit:
            break
        explicit = str(os.environ.get(key) or '').strip()
    return str(explicit or '').strip()


def proxy_hint() -> str:
    """「怎么配代理」的统一一句话（各处提示同一口径，别一处一个说法 ✓）"""
    address = proxy_of()
    keys = 'MINIBT_DESK_GLOBAL_PROXY / HTTPS_PROXY'
    if address:
        return f'当前代理：{address}（要换就用 {keys}）'
    return f'还没配代理 → 设 {keys} 再试'


def _opener(proxy: str = '', cookies: bool = False):
    """urllib opener（带代理；`cookies=True` 时带 cookie 罐 —— crumb 要它 ✓）"""
    address = proxy_of(proxy)
    handlers: list[Any] = []
    if address:
        handlers.append(
            urllib.request.ProxyHandler({'http': address, 'https': address}))
    if cookies:
        handlers.append(urllib.request.HTTPCookieProcessor(
            http.cookiejar.CookieJar()))
    return urllib.request.build_opener(*handlers)


def _crumb_session(proxy: str = '', force: bool = False
                   ) -> tuple[str, Any]:
    """拿 cookie + crumb（缓存 30 分钟；拿不到就返回 `('', opener)` ✓）"""
    address = proxy_of(proxy)
    now = time.time()
    with _CRUMB_LOCK:
        cached = _CRUMB.get('opener')
        if (not force and cached is not None
                and str(_CRUMB.get('proxy') or '') == address
                and now - float(_CRUMB.get('at') or 0.0) < CRUMB_TTL):
            return str(_CRUMB.get('crumb') or ''), cached
        opener = _opener(address, cookies=True)
        # ① 先碰一次 fc.yahoo.com（回 404 也照样种 cookie ✓）
        try:
            opener.open(urllib.request.Request(
                COOKIE_URL, headers={'User-Agent': USER_AGENT}),
                timeout=6.0).read(1)
        except urllib.error.HTTPError:
            ...
        except Exception:                                        # noqa: BLE001
            ...
        # ② 再取 crumb（纯文本短串）
        crumb = ''
        try:
            with opener.open(urllib.request.Request(
                    CRUMB_URL, headers={'User-Agent': USER_AGENT,
                                        'Accept': '*/*'}),
                    timeout=6.0) as response:
                crumb = response.read().decode('utf-8', 'ignore').strip()
        except Exception:                                        # noqa: BLE001
            crumb = ''
        if len(crumb) > 64 or '<' in crumb:        # 拿到的不是 crumb（是 HTML）
            crumb = ''
        _CRUMB.update({'crumb': crumb, 'opener': opener, 'proxy': address,
                       'at': now})
        return crumb, opener


def _with_crumb(url: str, crumb: str) -> str:
    if not crumb or 'crumb=' in url or 'finance.yahoo.com' not in url:
        return url
    return url + ('&' if '?' in url else '?') + 'crumb=' + urllib.parse.quote(
        crumb, safe='')


def _http_json(url: str, timeout: float = 8.0, proxy: str = ''):
    """GET → dict（浏览器 UA + 代理 + **Yahoo cookie/crumb**；失败抛 GlobalHttpError ✓）

    ★ 401/403 会**换一次 crumb 再试**（crumb 过期 / 被重置是最常见的 403 原因）✓
    """
    yahoo = 'finance.yahoo.com' in url
    crumb, opener = (_crumb_session(proxy) if yahoo
                     else ('', _opener(proxy)))
    for attempt in (0, 1):
        target = _with_crumb(url, crumb)
        request = urllib.request.Request(
            target, headers={'User-Agent': USER_AGENT,
                             'Accept': 'application/json'})
        try:
            with opener.open(request, timeout=float(timeout)) as response:
                return json.loads(
                    response.read().decode('utf-8', errors='ignore'))
        except urllib.error.HTTPError as error:
            body = ''
            try:
                body = error.read().decode('utf-8', errors='ignore')
            except Exception:                                    # noqa: BLE001
                ...
            if yahoo and error.code in (401, 403) and attempt == 0:
                crumb, opener = _crumb_session(proxy, force=True)
                continue
            raise GlobalHttpError(error.code, url, body) from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise GlobalHttpError(0, url, str(error)) from None
        except (ValueError, UnicodeDecodeError) as error:
            raise GlobalHttpError(0, url,
                                  f'响应不是 JSON：{error!r}') from None
    raise GlobalHttpError(403, url, '')


def _thin(values: list, points: int = 32) -> list[float]:
    """收盘序列抽稀到 `points` 个（首页迷你走势用；末位对齐最新 ✓）"""
    out = [float(item) for item in values if _finite(item) is not None]
    if len(out) <= points:
        return out
    step = len(out) / float(points)
    picked = [out[min(int(index * step), len(out) - 1)]
              for index in range(points - 1)]
    return picked + [out[-1]]


def _clock_seconds(value, offset: int = 0) -> str:
    """Yahoo 时间戳（秒）→ `HH:MM:SS` ✓"""
    number = _finite(value)
    if number is None or number <= 0:
        return ''
    try:
        import datetime as _dt

        stamp = _dt.datetime.fromtimestamp(number + offset, _dt.timezone.utc)
        return stamp.strftime('%H:%M:%S')
    except (OverflowError, OSError, ValueError):
        return ''


def _split_factors(block: dict, offset: int) -> list[tuple[int, float]]:
    """Yahoo `events.splits` → ``[(拆股发生时间 ns（本地时间轴）, 比例), …]`` ✓

    Yahoo 的 K 线是**拆股复权**价（NVDA 2024-06 10:1 → 2021 年显示 30.94，
    当时真价 ≈ 309.4）。要还原原始价就得按这些比例反算 ✓
    """
    events = block.get('events') or {}
    splits = events.get('splits') or {}
    out: list[tuple[int, float]] = []
    for item in (splits.values() if isinstance(splits, dict) else []):
        if not isinstance(item, dict):
            continue
        date = _finite(item.get('date'))
        numerator = _finite(item.get('numerator')) or 1.0
        denominator = _finite(item.get('denominator')) or 1.0
        if date is None or not denominator:
            continue
        ratio = float(numerator) / float(denominator)
        if ratio and ratio != 1.0:
            out.append((int(date + offset) * 10 ** 9, ratio))
    out.sort()
    return out


def _unadjust_splits(frame, factors) -> int:
    """把**拆股复权**价反算回原始价（T 之前 OHLC × r、volume ÷ r）✓

    返回被改动的行数（0 = 这几根没有拆股影响）。
    """
    if frame is None or not len(frame) or not factors:
        return 0
    stamps = frame['datetime']
    touched = 0
    for ts_ns, ratio in factors:
        mask = stamps < ts_ns
        if not mask.any():
            continue
        for col in ('open', 'high', 'low', 'close'):
            if col in frame.columns:
                frame.loc[mask, col] = frame.loc[mask, col] * ratio
        if 'volume' in frame.columns:
            frame.loc[mask, 'volume'] = frame.loc[mask, 'volume'] / ratio
        touched += int(mask.sum())
    return touched


def _resample(frame, cycle: int, base: int):
    """把 `base` 周期的 K 线重采样成 `cycle`（秒）✓"""
    try:
        import pandas as pd
    except ImportError:                                        # pragma: no cover
        return frame
    if frame is None or len(frame) == 0 or cycle <= base:
        return frame
    step_ns = int(cycle) * 10 ** 9
    stamps = pd.to_numeric(frame['datetime'], errors='coerce')
    bucket = (stamps // step_ns) * step_ns
    work = frame.assign(_bucket=bucket).sort_values('datetime')
    grouped = work.groupby('_bucket', sort=True)
    out = pd.DataFrame({
        'datetime': grouped['_bucket'].first(),
        'open': grouped['open'].first(),
        'high': grouped['high'].max(),
        'low': grouped['low'].min(),
        'close': grouped['close'].last(),
        'volume': grouped['volume'].sum(),
    })
    if 'symbol' in frame.columns:
        out['symbol'] = str(frame['symbol'].iloc[0])
    if 'duration' in frame.columns:
        out['duration'] = int(cycle)
    return out.reset_index(drop=True)


def export_csv(frame, name: str, folder: str = '') -> str:
    """K 线 frame → **minibt 本地数据集 CSV**（`~/.minibt/datas/<name>.csv`）✓

    * 列：`datetime,open,high,low,close,volume,symbol,duration`
      （`LocalStore._header()` 认的格式 ✓）；
    * `datetime` 写成 **交易所本地时间** `YYYY-MM-DD HH:MM:SS`
      （frame 里的 `datetime` 是纳秒 int64，已按 `gmtoffset` 平移过 ✓）；
    * 写好后：本地图表 / **回放** / **回测** / 策略 都能直接用这个名字 ✓
    """
    import pandas as pd

    text_name = str(name or '').strip() or 'global_data'
    safe = re.sub(r'[^A-Za-z0-9_.-]+', '_', text_name).strip('_') or 'global'
    target_dir = str(folder or '').strip() or DATAS_DIR
    os.makedirs(target_dir, exist_ok=True)
    path = os.path.join(target_dir, safe + '.csv')
    out = pd.DataFrame({
        'datetime': pd.to_datetime(
            pd.to_numeric(frame['datetime'], errors='coerce'), unit='ns'
        ).dt.strftime('%Y-%m-%d %H:%M:%S'),
        'open': frame['open'], 'high': frame['high'], 'low': frame['low'],
        'close': frame['close'], 'volume': frame.get('volume', 0),
        'symbol': frame['symbol'] if 'symbol' in frame.columns else text_name,
        'duration': (frame['duration'] if 'duration' in frame.columns
                     else 0),
    })
    tmp = path + '.tmp'
    out.to_csv(tmp, index=False, encoding='utf-8-sig')
    os.replace(tmp, path)
    return path


class GlobalFeed(BaseFeed):
    """全球市场行情源（Yahoo；**只读 + 延迟** ✓）"""

    kind = 'global'
    channel = 'global'
    label = '全球市场（Yahoo）'
    source_id = 'yahoo'
    #: ⚠ Yahoo 是**延迟**数据（分钟线 15~30 分钟）—— 不能当实时 ✗
    live = 'delayed'
    publish_delay = PUBLISH_DELAY
    #: Yahoo spark 只有最新价 / 涨跌 → 没有五档盘口 ✓
    has_book = False
    #: ★ Yahoo 的 OHLC 是**拆股复权**价（股息**不**调整，只有 `adjclose` 才含股息）
    #:   → 默认按 `events.splits` 反算回**原始价**（与交易所一致；回测 / 导出 CSV
    #:   才不会差 10 倍 ✗）。所以「原始价」这里不需要再做分红处理 ✓
    #:   实例属性在 `__init__` 里按 `unadjust_enabled()` 覆盖为 raw / adjusted ✓
    price_basis = 'raw'
    supports_trade = False
    #: 支持的周期（秒）—— 直取 + 重采样 → 覆盖 `CYCLES_SUPPORTED` 全部 ✓
    cycles = SUPPORTED_CYCLES
    read_only_reason = '全球行情（Yahoo）是只读参考数据，不支持下单'
    #: Yahoo 时间戳是 UTC 秒；帧里已按交易所本地时区平移过 → 这里不再平移 ✓
    time_shift_hours = 0
    quote_shift_hours = 0

    def __init__(self, *, offline: bool | None = None,
                 ttl: float = 0.0) -> None:
        super().__init__(None, 'global')
        env_offline = str(os.environ.get('MINIBT_DESK_GLOBAL_OFFLINE')
                          or '').strip().lower() in ('1', 'true', 'yes', 'on')
        self._offline = env_offline if offline is None else bool(offline)
        try:
            self.quote_ttl = max(5.0, float(
                ttl or os.environ.get('MINIBT_DESK_GLOBAL_TTL') or QUOTE_TTL))
        except (TypeError, ValueError):
            self.quote_ttl = QUOTE_TTL
        self._lock = threading.RLock()
        #: symbol → 报价行（`ROW_FIELDS`）
        self._rows: dict[str, dict] = {}
        #: (symbol, cycle) → {'frame': DataFrame, 'bars': int, 'at': float}
        self._frames: dict[tuple[str, int], dict[str, Any]] = {}
        self._wanted: dict[tuple[str, int], int] = {}
        self._wanted_at: dict[tuple[str, int], float] = {}
        self._visible: set[str] = set()
        self._charts: set[str] = set()
        #: 首页面板 / 自选 / 气泡临时要的代码 → 时间戳（60 秒后清 ✓）
        self._extra_at: dict[str, float] = {}
        self._quote_at = 0.0
        self._closed = False
        self._warned: set[str] = set()
        self._status: dict[str, Any] = {'ok': False, 'error': '',
                                        'updated': 0.0, 'rounds': 0}
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        #: 请求节流 / 退避（429 / 网络错后冷却，别继续打 ✓）
        #: `min_interval=0.05` 礼貌节流（Yahoo 非官方接口，别打太密 ✓）
        self._gate = RequestGate(min_interval=0.05, base_cooldown=2.0,
                                 max_cooldown=60.0)
        #: Yahoo 说「查不到」的代码（404）→ 不再每轮重试 ✓
        self._bad_symbols: set[str] = set()
        #: `_step()` 串行锁（后台线程 + `ensure_klines()` 可能同时在跑 ✓）
        self._step_lock = threading.RLock()
        #: symbol → 见过的拆股（`[{'at': ns, 'ratio': 10.0}, …]`）✓
        self._splits: dict[str, list[dict[str, Any]]] = {}
        #: 单次 HTTP 超时（秒）—— `--check` 探活时会临时收紧 ✓
        try:
            self.http_timeout = max(1.0, float(
                os.environ.get('MINIBT_DESK_GLOBAL_TIMEOUT') or 8.0))
        except (TypeError, ValueError):
            self.http_timeout = 8.0
        #: 是否反算原始价（False = 保留 Yahoo 复权价，图表没有拆股缺口 ✓）
        self.un_adjust = unadjust_enabled()
        self.price_basis = 'raw' if self.un_adjust else 'adjusted'
        if not self._offline:
            # ★ 在线：首屏先显示上次的报价（磁盘缓存），后台再刷新 ✓
            # ★ 离线（测试 / 演示）：连缓存也不读 → 完全安静、可预测 ✓
            self._load_disk_cache()
            self._thread = threading.Thread(
                target=self._loop, name='desk-global', daemon=True)
            self._thread.start()

    # ------------------------------------------------------------ 能力
    def available(self) -> bool:
        return not self._offline and not self._closed

    def status(self) -> dict[str, Any]:
        with self._lock:
            state = dict(self._status)
            state['bad'] = len(self._bad_symbols)
            state['bad_symbols'] = sorted(self._bad_symbols)[:12]
            if self._splits:
                state['splits'] = {key: list(value)
                                   for key, value in
                                   list(self._splits.items())[:8]}
        try:
            state['gate'] = self._gate.state()
        except Exception:                                        # noqa: BLE001
            ...
        state['proxy'] = proxy_of()
        return state

    def exchanges(self, ins_class: str) -> list:
        """该类型下的「交易所」chips（全球只有 Yahoo 一个来源 ✓）"""
        key = str(ins_class or '').upper()
        if key in ('GLOBAL_INDEX', 'GLOBAL_FX', 'GLOBAL_FUT', 'GLOBAL_RATE',
                   'GLOBAL_CRYPTO'):
            return [('YAHOO', 'Yahoo')]
        return []

    def set_visible(self, symbols: list[str]) -> None:
        with self._lock:
            self._visible = {str(item) for item in (symbols or []) if item}
        self._wake.set()

    def set_charts(self, symbols: list[str]) -> None:
        with self._lock:
            self._charts = {str(item) for item in (symbols or []) if item}
        self._wake.set()

    def warm(self) -> None:
        """预热：把面板里的品种都排进刷新队列 ✓"""
        self._touch([symbol for _name, items in GLOBAL_GROUPS
                     for symbol in items])
        self._wake.set()

    # ------------------------------------------------------------ 清单 / 名称
    def name_of(self, symbol: str) -> str:
        text = str(symbol or '')
        item = INSTRUMENTS.get(text)
        if item:
            return str(item.get('name') or '')
        # ★ 保底的股票类代码（`US.AAPL` / `HK.00700`）→ 去掉交易所前缀当名字 ✓
        head, sep, tail = text.partition('.')
        if sep and tail.strip() and head.upper() in _YAHOO_SUFFIX:
            return tail.strip()
        return super().name_of(symbol)

    def valid_symbol(self, symbol: str) -> bool:
        """`GLOBAL.*` + 股票类前缀（兜底用；绝不送进天勤 / 富途 ✓）"""
        return is_yahoo_any(symbol)

    def capabilities(self) -> dict:
        """能力声明 + **复权口径**（用户 2026-12-25 复查）✓

        * `price_adjust = 'split'`：Yahoo 的 OHLC **只**做拆股调整，股息不调整
          （含股息的只有 `indicators.adjclose`，我们没拿来当价格用）→
          所以我们反算拆股后 = **交易所原始价**，不需要再处理分红 ✓
        * `yahoo_fallback = True`：富途没连时，`US.` / `HK.` / `TSE.` 这类
          股票代码也能由本源兜底（延迟）✓
        """
        caps = super().capabilities()
        caps['price_adjust'] = 'split'
        caps['yahoo_fallback'] = True
        return caps

    def contracts(self, ins_class: str, exchange: str = '') -> list[str]:
        """全球品种清单（静态目录；**只读缓存** ✓）"""
        want = str(ins_class or '').upper()
        out = []
        for symbol, item in INSTRUMENTS.items():
            if want and str(item.get('type') or '').upper() != want:
                continue
            out.append(symbol)
        return out

    def contracts_local(self, ins_class: str, exchange: str = '') -> list[str]:
        return self.contracts(ins_class, exchange)

    # ------------------------------------------------------------ 报价（只读缓存）
    def _touch(self, symbols) -> None:
        """把代码排进后台刷新队列（60 秒内有效 ✓）"""
        now = time.monotonic()
        with self._lock:
            for symbol in symbols or []:
                text = str(symbol or '')
                if text and is_yahoo_any(text):
                    self._extra_at[text] = now

    def quotes(self, symbols: list[str]) -> list[dict]:
        """批量报价（**只读缓存**；缺的排进后台，下一拍再取 ✓）"""
        out: list[dict] = []
        missing: list[str] = []
        with self._lock:
            for symbol in symbols or []:
                text = str(symbol or '')
                item = self._rows.get(text)
                if item is not None:
                    out.append(dict(item))
                elif is_yahoo_any(text):
                    missing.append(text)
        if missing:
            self._touch(missing)
            self._wake.set()
        return out

    def spec(self, symbol: str):
        """单个品种的「天勤 Quote 形状」（预览气泡 / 二级报价用 ✓）"""
        symbol = str(symbol or '')
        with self._lock:
            item = self._rows.get(symbol)
        if item is None:
            if is_yahoo_any(symbol):
                self._touch([symbol])
                self._wake.set()
            return None
        return SimpleNamespace(
            symbol=symbol,
            instrument_name=str(item.get('name') or self.name_of(symbol)),
            last_price=item.get('last'),
            bid_price1=item.get('bid_price1'),
            ask_price1=item.get('ask_price1'),
            bid_volume1=item.get('bid_volume1'),
            ask_volume1=item.get('ask_volume1'),
            volume=item.get('volume'),
            open=item.get('open'),
            highest=item.get('high'),
            lowest=item.get('low'),
            pre_close=item.get('pre_close'),
            pre_settlement=item.get('pre_settlement'),
            upper_limit=None, lower_limit=None,
            price_tick=item.get('price_tick'),
            datetime=str(item.get('quote_time') or ''),
        )

    # ------------------------------------------------------------ K 线（只读缓存）
    def klines(self, symbol: str, cycle: int, length: int = 500):
        """K 线（**只读缓存**；未命中 → `None`，后台线程去补 ✓）

        ⚠ 与 `CryptoFeed.klines` 同一约定：这里**绝不发 HTTP**
          （`_refresh_tabs` 在主线程每拍都调，发请求就会卡窗 ✗）。
        """
        symbol = str(symbol or '')
        try:
            cycle = int(cycle or 60)
        except (TypeError, ValueError):
            cycle = 60
        try:
            length = max(1, int(length or 500))
        except (TypeError, ValueError):
            length = 500
        if not is_yahoo_any(symbol):
            return None
        # 不支持的周期 → 用更细的周期缓存，读的时候重采样 ✓
        base_cycle = int(RESAMPLE_FROM.get(cycle, cycle) or cycle)
        key = (symbol, base_cycle)
        now = time.monotonic()
        with self._lock:
            if not self._offline:
                self._wanted[key] = min(length, MAX_BARS)
                self._wanted_at[key] = now
            entry = self._frames.get(key)
        if entry is None:
            self._wake.set()
            return None
        frame = entry.get('frame')
        if frame is None:
            return None
        if base_cycle != cycle:
            frame = _resample(frame, cycle, base_cycle)
        try:
            if length < len(frame):
                frame = frame.tail(length)
        except Exception:                                        # noqa: BLE001
            ...
        return transform_ohlc_frame(frame)


    # ------------------------------------------------------------ 后台线程
    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._step()
            except Exception as error:                           # noqa: BLE001
                with self._lock:
                    self._status.update({'ok': False, 'error': repr(error)})
                desk_print(f'[desk] 全球行情后台异常：{error!r}')
            self._wake.wait(0.5)
            self._wake.clear()

    def _step(self) -> None:
        if self._closed or self._offline:
            return
        with self._step_lock:          # 后台线程 / ensure_klines 串行化 ✓
            self._step_locked()

    def _step_locked(self) -> None:
        now = time.monotonic()
        with self._lock:
            self._status['rounds'] = int(self._status.get('rounds') or 0) + 1
            self._extra_at = {key: stamp for key, stamp
                              in self._extra_at.items()
                              if now - stamp < 60.0}
            targets = (set(self._visible) | set(self._charts)
                       | set(self._extra_at))
            # ★ Yahoo 返回 404 的代码不再每轮重试（省请求 + 不刷日志 ✓）
            targets -= self._bad_symbols
            wanted = {key: value for key, value in self._wanted.items()
                      if key[0] not in self._bad_symbols}
            # 关掉的图表 5 分钟没再要 → 清掉（别越攒越多 ✗）
            stale = [key for key, stamp in self._wanted_at.items()
                     if now - stamp > 300.0]
            for key in stale:
                self._wanted.pop(key, None)
                self._wanted_at.pop(key, None)
                self._frames.pop(key, None)
        if targets and now - self._quote_at >= self.quote_ttl:
            self._quote_at = now
            self._refresh_quotes(sorted(targets))
        for (symbol, cycle), length in wanted.items():
            self._refresh_frame(symbol, cycle, length)

    # ------------------------------------------------------------ 网络：报价
    def _refresh_quotes(self, symbols: list[str]) -> None:
        unknown = [item for item in symbols if not is_yahoo_any(item)]
        if unknown:
            self._warn('skip:' + unknown[0],
                       f'全球行情只接 GLOBAL.* / 股票类代码，已跳过：{unknown[:3]}')
        targets = [item for item in symbols if is_yahoo_any(item)]
        if not targets:
            return
        rows: dict[str, dict] = {}
        for start in range(0, len(targets), SPARK_CHUNK):
            chunk = targets[start:start + SPARK_CHUNK]
            joined = ','.join(yahoo_symbol(item) for item in chunk)
            url = (SPARK_URL + '?symbols='
                   + urllib.parse.quote(joined, safe='')
                   + '&range=1d&interval=5m')
            if not self._wait_gate():
                return              # 长冷却（429 / 连续失败）→ 跳过这一轮 ✓
            try:
                payload = _http_json(url, timeout=self.http_timeout)
            except GlobalHttpError as error:
                self._note_error('spark:' + chunk[0], error,
                                 symbols=chunk)
                continue
            except Exception as error:                           # noqa: BLE001
                self._note_error('spark:' + chunk[0],
                                 GlobalHttpError(0, url, repr(error)),
                                 symbols=chunk)
                continue
            self._gate.success()
            by_yahoo = {yahoo_symbol(item): item for item in chunk}
            for key, value in (payload or {}).items():
                symbol = by_yahoo.get(str(key))
                if not symbol or not isinstance(value, dict):
                    continue
                row = self._row_of(symbol, value)
                if row is not None:
                    rows[symbol] = row
        if not rows:
            return
        with self._lock:
            self._rows.update(rows)
            self._status.update({'ok': True, 'error': '',
                                 'updated': time.time()})
        self._save_disk_cache()

    def _row_of(self, symbol: str, value: dict) -> dict | None:
        """Yahoo spark 条目 → desk 报价行（`ROW_FIELDS`）✓"""
        closes = [item for item in (value.get('close') or [])
                  if _finite(item) is not None]
        last = _finite(value.get('fulldayPrice'))
        if last is None and closes:
            last = float(closes[-1])
        if last is None:
            return None
        pre_close = (_finite(value.get('previousClose'))
                     or _finite(value.get('chartPreviousClose')))
        chg = _finite(value.get('fulldayChange'))
        chg_pct = _finite(value.get('fulldayChangePercent'))
        if chg is None and pre_close:
            chg = last - pre_close
        if chg_pct is None and pre_close:
            chg_pct = (last - pre_close) / pre_close * 100.0
        meta = INSTRUMENTS.get(symbol) or {}
        tick = _finite(meta.get('tick')) or 0.01
        stamp = (_finite(value.get('end')) or _finite(value.get('start'))
                 or 0)
        return _symbols.row(
            symbol=symbol,
            name=str(meta.get('name') or self.name_of(symbol) or symbol),
            last=last,
            bid_price1=None, bid_volume1=None,
            ask_price1=None, ask_volume1=None,
            upper_limit=None, lower_limit=None,
            chg=chg, chg_pct=chg_pct,
            volume=None, open=None, high=None, low=None,
            pre_close=pre_close, pre_settlement=pre_close,
            quote_time=_clock_seconds(stamp),
            price_tick=tick,
            decimals=_symbols.decimals_from_tick(tick),
            spark=_thin(closes, 32),
            # ★ 行级元数据：来源 + 延迟（前端 / 工具据此标「延迟」）✓
            source='yahoo',
            delay=PUBLISH_DELAY,
        )

    # ------------------------------------------------------------ 网络：K 线
    def _refresh_frame(self, symbol: str, cycle: int, length: int) -> None:
        if self._closed or self._offline:
            return
        key = (symbol, cycle)
        now = time.monotonic()
        with self._lock:
            entry = self._frames.get(key)
        if entry is None:
            # ★ 内存没有 → 先看**磁盘**（上次的 K 线；重启不用重拉 ✓）
            cached = self._load_frame_from_disk(symbol, cycle)
            if cached is not None:
                with self._lock:
                    self._frames[key] = {'frame': cached,
                                         'bars': int(len(cached)), 'at': 0.0}
                entry = None      # 继续往下 → 后台仍会刷新最新 ✓
        elif now - float(entry.get('at') or 0) < KLINE_TTL:
            return
        spec = CYCLE_RANGE.get(int(cycle))
        if spec is None:
            self._warn(f'cycle:{cycle}',
                       f'全球行情没有 {cycle} 秒周期 → 用更细周期重采样')
            return
        rng, interval = spec
        # ★ `events=split`：带上拆股信息 → `_frame_of()` 才能反算原始价 ✓
        url = (CHART_URL.format(symbol=urllib.parse.quote(
            yahoo_symbol(symbol), safe=''))
            + f'?range={rng}&interval={interval}&events=split')
        if not self._wait_gate():
            return                  # 长冷却 → 跳过这一轮 ✓
        try:
            payload = _http_json(url, timeout=self.http_timeout)
        except GlobalHttpError as error:
            self._note_error(f'kline:{symbol}:{cycle}', error,
                             symbols=[symbol])
            return
        except Exception as error:                               # noqa: BLE001
            self._note_error(f'kline:{symbol}:{cycle}',
                             GlobalHttpError(0, url, repr(error)),
                             symbols=[symbol])
            return
        self._gate.success()
        frame = self._frame_of(payload, symbol, cycle)
        if frame is None or len(frame) == 0:
            return
        bars = int(len(frame))
        with self._lock:
            self._frames[key] = {'frame': frame, 'bars': bars, 'at': now}
            self._status.update({'ok': True, 'error': '',
                                 'updated': time.time()})
        self._save_frame_to_disk(symbol, cycle, frame)   # ★ 落盘 ✓

    def _frame_of(self, payload: dict, symbol: str, cycle: int):
        """Yahoo `chart` 响应 → DataFrame（datetime 是**交易所本地时间** ✓）"""
        try:
            import pandas as pd
        except ImportError:                                    # pragma: no cover
            return None
        try:
            result = ((payload or {}).get('chart') or {}).get('result') or []
            block = result[0]
        except (IndexError, TypeError, KeyError):
            return None
        if not isinstance(block, dict):
            return None
        stamps = block.get('timestamp') or []
        quote = ((block.get('indicators') or {}).get('quote') or [{}])[0]
        opens = quote.get('open') or []
        highs = quote.get('high') or []
        lows = quote.get('low') or []
        closes = quote.get('close') or []
        volumes = quote.get('volume') or []
        if not stamps:
            return None
        # ★ 显示用交易所本地时间：`meta.gmtoffset` = 该所相对 UTC 的秒数 ✓
        meta = block.get('meta') or {}
        offset = int(_finite(meta.get('gmtoffset')) or 0)
        data = []
        for index, stamp in enumerate(stamps):
            ts = _finite(stamp)
            if ts is None:
                continue
            close = _finite(closes[index] if index < len(closes) else None)
            if close is None:
                continue
            data.append((
                int(ts + offset) * 10 ** 9,
                _finite(opens[index] if index < len(opens) else None),
                _finite(highs[index] if index < len(highs) else None),
                _finite(lows[index] if index < len(lows) else None),
                close,
                _finite(volumes[index] if index < len(volumes) else None)
                or 0.0,
            ))
        if not data:
            return None
        frame = pd.DataFrame(data, columns=['datetime', 'open', 'high', 'low',
                                            'close', 'volume'])
        frame = frame.dropna(subset=['datetime'])
        frame = frame.drop_duplicates(subset=['datetime'], keep='last')
        frame = frame.sort_values('datetime').reset_index(drop=True)
        frame['symbol'] = symbol
        frame['duration'] = int(cycle)
        name = str(meta.get('shortName') or '')
        if name and not self.name_of(symbol):
            self.remember({symbol: name})
        # ★ 复权处理：Yahoo 给的是拆股复权价 → 反算成**原始价**（与交易所一致）✓
        factors = _split_factors(block, offset)
        if factors and self.un_adjust:
            rows = _unadjust_splits(frame, factors)
            if rows:
                with self._lock:
                    self._splits[str(symbol)] = [
                        {'at': int(ts // 10 ** 9), 'ratio': float(ratio)}
                        for ts, ratio in factors]
                self._warn('split:' + str(symbol),
                           f'{symbol} 有拆股 → 已把 {rows} 根 K 线反算成原始价'
                           '（Yahoo 给的是复权价）')
        return frame.tail(MAX_BARS).reset_index(drop=True)

    # ------------------------------------------------------ K 线磁盘缓存
    @staticmethod
    def _frame_path(symbol: str, cycle: int) -> str:
        safe = re.sub(r'[^A-Za-z0-9_]+', '_', str(symbol or '')).strip('_')
        return os.path.join(KLINES_DIR, f'{safe or "global"}_{int(cycle)}.pkl')

    def _load_frame_from_disk(self, symbol: str, cycle: int):
        """读磁盘上的 K 线缓存（重启 / 冷启动秒开；没有 → None ✓）"""
        path = self._frame_path(symbol, cycle)
        try:
            if time.time() - os.path.getmtime(path) > KLINE_DISK_TTL:
                return None
        except OSError:
            return None
        try:
            import pandas as pd

            frame = pd.read_pickle(path)
        except Exception:                                        # noqa: BLE001
            return None
        if frame is None or not hasattr(frame, 'columns') or not len(frame):
            return None
        if 'datetime' not in frame.columns:
            return None
        return frame

    def _save_frame_to_disk(self, symbol: str, cycle: int, frame) -> None:
        """写磁盘缓存（原子替换）+ 顺手清理旧的 ✓"""
        try:
            os.makedirs(KLINES_DIR, exist_ok=True)
            path = self._frame_path(symbol, cycle)
            tmp = path + '.tmp'
            frame.to_pickle(tmp)
            os.replace(tmp, path)
        except Exception:                                        # noqa: BLE001
            return
        try:
            files = [(os.path.getmtime(os.path.join(KLINES_DIR, name)),
                      os.path.join(KLINES_DIR, name))
                     for name in os.listdir(KLINES_DIR)
                     if name.endswith('.pkl')]
            if len(files) > KLINE_DISK_FILES:
                for _stamp, path in sorted(files)[:len(files)
                                                  - KLINE_DISK_FILES]:
                    try:
                        os.remove(path)
                    except OSError:
                        ...
        except Exception:                                        # noqa: BLE001
            ...

    def _load_disk_cache(self) -> None:
        """启动先读上次的报价（12 小时内有效）→ 首屏不空等 ✓"""
        try:
            with open(CACHE_FILE, encoding='utf-8') as handle:
                data = json.load(handle)
        except Exception:                                        # noqa: BLE001
            return
        if not isinstance(data, dict):
            return
        at = _finite(data.get('at')) or 0.0
        if time.time() - at > CACHE_TTL:
            return
        rows = data.get('rows')
        if not isinstance(rows, dict):
            return
        clean: dict[str, dict] = {}
        for symbol, item in rows.items():
            if is_yahoo_any(symbol) and isinstance(item, dict):
                clean[str(symbol)] = item
        if clean:
            with self._lock:
                self._rows.update(clean)

    def _save_disk_cache(self) -> None:
        try:
            with self._lock:
                rows = {key: dict(value) for key, value
                        in self._rows.items()}
            folder = os.path.dirname(CACHE_FILE)
            if folder:
                os.makedirs(folder, exist_ok=True)
            tmp = CACHE_FILE + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as handle:
                json.dump({'at': time.time(), 'rows': rows}, handle,
                          ensure_ascii=False)
            os.replace(tmp, CACHE_FILE)
        except Exception:                                        # noqa: BLE001
            ...

    # ------------------------------------------------------------ 其它
    def drop_symbol(self, symbol: str) -> None:
        """Yahoo 不会抛 `non-existent instrument`；这里只清这个品种的全部缓存 ✓"""
        symbol = str(symbol or '')
        if not symbol:
            return
        with self._lock:
            self._rows.pop(symbol, None)
            for bucket in (self._frames, self._wanted, self._wanted_at):
                for key in [item for item in bucket if item[0] == symbol]:
                    bucket.pop(key, None)

    def _wait_gate(self, timeout: float = 0.6) -> bool:
        """等 gate 放行（**后台线程**可以短等；长冷却直接放弃这一轮）✓

        `RequestGate.success()` 会把 `_next_at` 推到 `now + min_interval`
        → 同一轮里的第 2 / 3 个 chunk 会被拒（以前 `return` 整轮掐断 ✗）。
        这里短等让 `min_interval` 过去；**429 / 连续失败的长冷却**（> 0.5s）
        则立刻返回 False，别在这儿磨时间。
        """
        try:
            state = self._gate.state()
        except Exception:                                        # noqa: BLE001
            return True
        if float(state.get('cooldown_ms') or 0) > 500.0:
            return False
        deadline = time.monotonic() + max(0.0, float(timeout))
        while True:
            if self._gate.allow():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.02)

    def _note_error(self, key: str, error: GlobalHttpError,
                    symbols=None) -> None:
        """把 Yahoo 的错误**分类**处理（404 / 429 / 网络）✓

        * 404：Yahoo 查不到这个代码 → 记 `_bad_symbols`（不再重试）+ 只提示一次；
        * 429/418：被限流 → `RequestGate` 退避（5s 起，最高 60s）+ 提示一次；
        * 0（超时 / 代理不通）：退避 + 提示一次（并提示可以配代理）。
        """
        status = int(getattr(error, 'status', 0) or 0)
        detail = str(getattr(error, 'body', '') or '')[:120]
        with self._lock:
            self._status.update({'ok': False, 'error': f'{status} {detail}'
                                 if detail else str(error)[:200],
                                 'error_status': status})
        if status == 404:
            bad = [str(item) for item in (symbols or []) if item]
            with self._lock:
                self._bad_symbols.update(bad)
            self._warn('404:' + key,
                       f'Yahoo 查不到这些代码（404）：{bad[:3]} → 已跳过')
            return
        self._gate.failure(error)
        if status in (429, 418):
            self._warn('rate:' + key,
                       '被 Yahoo 限流（429）→ 已退避，稍后自动重试')
            return
        if status in (401, 403):
            # ★ 403 是 Yahoo 现在最常见的拒绝（没 cookie/crumb、或 IP 被拦）→
            #   状态里只放一句人话，别把整张 HTML 页塞进去（以前 status.error
            #   里全是 `<!DOCTYPE html>` 几百字 ✗）
            with self._lock:
                self._status.update({
                    'ok': False, 'error_status': status,
                    'error': f'HTTP {status}：Yahoo 拒绝请求（cookie/crumb 没拿到，'
                             '或当前 IP / 网络被拦 → 试试配代理）'})
            self._warn('deny:' + key,
                       f'Yahoo 拒绝请求（HTTP {status}）→ 已换 crumb 重试一次；'
                       + proxy_hint())
            return
        if status == 0:
            proxy = proxy_of()
            self._warn('net:' + key,
                       '连不上 Yahoo（超时 / 网络不通）· ' + proxy_hint())
            return
        self._warn('http:' + key, f'Yahoo 返回 HTTP {status}：{detail}')

    def ensure_klines(self, symbol: str, cycle: int, length: int = 500,
                      timeout: float = 6.0):
        """**同步**取 K 线：没缓存就在当前线程跑 `_step()` 直到拿到 / 超时 ✓

        `klines()` 只读缓存（主线程不能等）；MCP 工具（`desk_market`）/
        回测 / 策略这种「就是要现在拿到」的场景用这里 ✓
        """
        frame = self.klines(symbol, cycle, length)
        if frame is not None and len(frame):
            return frame
        if self._closed or self._offline or not is_yahoo_any(symbol):
            return frame
        deadline = time.monotonic() + max(0.0, float(timeout))
        while time.monotonic() < deadline and not self._closed:
            try:
                self._step()
            except Exception:                                    # noqa: BLE001
                ...
            frame = self.klines(symbol, cycle, length)
            if frame is not None and len(frame):
                return frame
            time.sleep(0.05)
        return frame

    def export_dataset(self, symbol: str, cycle: int = 86400,
                       name: str = '', timeout: float = 10.0) -> dict:
        """把全球品种的 K 线导出成**本地数据集**（回测 / 回放直接用）✓

        返回 ``{'ok', 'name', 'path', 'rows', 'symbol', 'cycle'}``；
        写好后在「本地图表」里就能看到这个名字（`desk_local{action:'list'}`）✓
        """
        symbol = str(symbol or '')
        if not is_yahoo_any(symbol):
            return {'ok': False, 'error': f'{symbol} 不是全球品种（应形如 GLOBAL.SPX）'}
        frame = self.ensure_klines(symbol, int(cycle), MAX_BARS,
                                   timeout=timeout)
        if frame is None or not len(frame):
            return {'ok': False, 'error': f'{symbol} 没有 K 线（网络 / 周期？）'}
        label = str(name or '').strip() or (
            f"{symbol.replace('.', '_')}_{cycle_label(cycle)}")
        try:
            path = export_csv(frame, label)
        except Exception as error:                               # noqa: BLE001
            return {'ok': False, 'error': f'写 CSV 失败：{error!r}'}
        return {'ok': True, 'name': label, 'path': path,
                'rows': int(len(frame)), 'symbol': symbol,
                'cycle': int(cycle)}

    def _warn(self, key: str, text: str) -> None:
        """同一条提示只打一次（别刷屏 ✓）"""
        if key in self._warned:
            return
        self._warned.add(key)
        if self._closed:
            return
        desk_print(f'[desk] {text}')

    def close(self) -> None:
        self._closed = True
        self._stop.set()
        self._wake.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.0)
        self._thread = None
