# -*- coding: utf-8 -*-
"""desk app.py 纯工具函数（P2-1 / P2-2 拆分，旧 app 继续 re-export）。"""
from __future__ import annotations

import os
import re
import subprocess
import threading
import sys
import time
from typing import Any

from .values import _field_local, _num_local
from . import symbols as _symbols

_BAD_CHARS = set('<>:"/\\|?*\n\r\t')

_ONLINE_SYMBOL_RE = re.compile(r'^(?:KQ\.|[A-Za-z]{2,8}\.[^\s]+$)')


def _is_stock(symbol: str) -> bool:
    # ★ desk 里股票统一写**天勤风格** `SSE./SZSE.`（`SH./SZ.` 是富途写法）
    #   以前只认 `SH/SZ/HK/US` → `SSE.600007` 被当成期货：
    #   默认周期给成 1 分钟、spark 也被喂给富途（订阅失败）✗
    return str(symbol or '').split('.')[0].upper() in (
        'SH', 'SZ', 'HK', 'US', 'SSE', 'SZSE', 'BSE')

def _is_online_symbol(symbol: str) -> bool:
    """是否为可订阅在线行情的合约代码（排除本地 CSV 裸名 ✓）"""
    text = str(symbol or '').strip()
    return bool(text and _ONLINE_SYMBOL_RE.match(text))

def _compact_num(value) -> str:
    """成交量 / 金额缩写（首页信号卡用）✓"""
    number = _num_local(value)
    if number is None:
        return '--'
    absolute = abs(number)
    if absolute >= 1e8:
        return f'{number / 1e8:.2f}亿'
    if absolute >= 1e4:
        return f'{number / 1e4:.2f}万'
    return str(int(number))

def _clock_of(stamp, shift_hours: int = 0) -> str:
    """时间戳 → ``HH:MM:SS``（**按 UTC+偏移**，不受本机时区影响 ✓）

    以前用 `time.localtime()`：在 UTC 的机器上就显示 UTC（比北京时间少 8h ✗）；
    现在固定 `gmtime(seconds + shift*3600)`，期货传 8 就是北京时间 ✓
    """
    if isinstance(stamp, str):
        head = stamp.split('.')[0]
        return head[-8:] if len(head) >= 8 else stamp
    try:
        seconds = int(stamp) // 1_000_000_000
        return time.strftime('%H:%M:%S',
                             time.gmtime(seconds + int(shift_hours) * 3600))
    except (TypeError, ValueError, OSError):
        return ''

def _indicator_split(key) -> tuple[str, str]:
    """指标实例 key → (基础 key, 实例 uid) ✓

    同一个指标可以用不同参数重复加载：第二份起 key 形如 `pta_sma#2` /
    `pta_sma:sma#2`。`#` 只用于**实例**，不参与目录匹配 / 删除分组。
    """
    text = str(key or '').strip()
    if '#' not in text:
        return text, ''
    head, tail = text.rsplit('#', 1)
    if tail and all(ch.isalnum() or ch == '-' for ch in tail):
        return head, tail
    return text, ''

def _indicator_entry_sig(params) -> str:
    import json
    return json.dumps(params or {}, sort_keys=True, default=str,
                      ensure_ascii=False)

def _update_indicator_entry(selected, key: str, params: dict,
                            instance: str = '', overlay=None):
    """按实例更新已存在的指标参数 / 主副图；返回 (列表, 是否找到) ✓"""
    key = str(key or '')
    identity = str(instance or '')
    params = dict(params or {})
    out = []
    updated = False
    for item in selected or []:
        item = dict(item)
        if not updated and _same_indicator_key(
                item.get('key'), identity or key):
            item['params'] = params
            if overlay is not None:
                item['overlay'] = bool(overlay)
            updated = True
        out.append(item)
    return out, updated

def _merge_indicator_entry(selected, key: str, params: dict,
                           overlay=None, uid: str = '') -> list:
    """把一个指标**作为新实例**加入列表（同参数也允许重复 ✓）

    设置页改参数走 `_update_indicator_entry()`，不会走这里；
    这样点两次同一个指标 = 两根线，之后可以在 ⚙ 里各自改参数 ✓

    ``uid``：恢复布局 / 工作区时保留原图表里的实例编号（`#2` / `#3`）；
    同名同参数的多实例必须按原编号各自恢复，不能再按基础 key 去重 ✓
    """
    key = str(key or '')
    params = dict(params or {})
    out = [dict(item) for item in (selected or [])]
    key_base, key_uid = _indicator_split(key)
    base = key_base
    explicit_uid = str(uid or key_uid or '').strip()
    if explicit_uid:
        entry_key = f'{base}#{explicit_uid}'
    else:
        uids = []
        same_base = False
        for item in out:
            if not _same_indicator_key(item.get('key'), base):
                continue
            same_base = True
            _base, item_uid = _indicator_split(item.get('key'))
            if item_uid.isdigit():
                uids.append(int(item_uid))
        if uids:
            entry_key = f'{base}#{max(uids) + 1}'
        elif same_base:
            entry_key = f'{base}#2'
        else:
            entry_key = base
    entry = {'key': entry_key, 'params': params}
    if overlay is not None:
        entry['overlay'] = bool(overlay)
    out.append(entry)
    return out

def _same_indicator_key(left, right) -> bool:
    """两个指标 key 算不算"同一个"（**忽略大小写 / 忽略 `:线名` 后缀** ✓）

    v1.3.7-109：用户格 1 挂着大写 `tqta_MACD`，删除时点 `tqta_macd`
    或 `pta_macd` 都删不掉（以前是 `item['key'] != key` 严格比较 ✗）。

    ★ 2026-11-24：`tv:MACD` / `pi:分类/文件名` 这种 key 本身**带冒号**，
      不能再简单 `split(':', 1)[0]`（会把所有 TradingView / 个人指标都归成
      `tv` / `pi` → 点一个删一片 ✗）。现在和 `_base_indicator_entries()`
      同一套切分规则：

      * `tv:MACD:trend` → `tv:MACD`
      * `pi:cat/fn:line` → `pi:cat/fn`（只有一个冒号的 `pi:cat/fn` 原样）
      * `pta_sma:sma` → `pta_sma`
    """
    def base(value) -> str:
        text, _uid = _indicator_split(value)
        lower = text.lower()
        if lower.startswith('tv:'):
            return ':'.join(text.split(':')[:2]).lower()
        if lower.startswith('pi:'):
            return (text.rsplit(':', 1)[0]
                    if text.count(':') >= 2 else text).lower()
        return text.split(':', 1)[0].strip().lower()

    target = base(right)
    if not target:
        return False
    right_uid = _indicator_split(right)[1]
    if right_uid:
        return (base(left) == target
                and _indicator_split(left)[1] == right_uid)
    return base(left) == target

def _tick_side(item, price) -> str:
    """分笔方向（对比买卖一；拿不到 → 空 ✓）"""
    bid = _num_local(item.get('bid_price1'))
    ask = _num_local(item.get('ask_price1'))
    if price is None:
        return ''
    if ask is not None and price >= ask:
        return '买'
    if bid is not None and price <= bid:
        return '卖'
    return ''

def _position_side(row, volume, price_keys, profit_keys, label) -> dict | None:
    """一格/一侧持仓 → `{volume, avg, profit, side}` ✓

    ★ 成本价必须和盈亏**自洽**（用户实测 SHFE.ag2612 2026-11-03 ✗）：
      天勤的 `open_price_*` 是**今仓开仓均价**，`position_price_*` 才是持仓
      成本（`float_profit_*` 按它算）。以前这里优先 `open_price_*` →
      持仓线画在 11,780.33、标签却写「亏损 24,195」，而现价 11,748 →
      用户看着是「明明该盈利」✗。现在走 `accounts.position_cost()`：
      取 `position_price_*`，并用盈亏反推校验 ✓
    """
    if not volume:
        return None
    try:
        from .accounts import position_cost
    except Exception:                                            # noqa: BLE001
        position_cost = None
    if position_cost is not None:
        price, profit = position_cost(row, volume, price_keys, profit_keys,
                                      label)
    else:                                                        # pragma: no cover
        price = _num_local(_field_local(row, price_keys[0]))
        profit = _num_local(_field_local(row, profit_keys[0]))
    return {'volume': float(volume), 'avg': price, 'profit': profit,
            'side': label}

def _alert_crossed(cross: str, prev, last: float, price: float) -> bool:
    """预警方向判断（``prev`` 为 None 时退回「靠近即触发」✓）"""
    tol = max(1e-9, abs(price) * 0.0005)
    if prev is None:
        return abs(last - price) <= tol
    if cross == '上穿':
        return prev < price <= last
    if cross == '下穿':
        return prev > price >= last
    # 穿过：两侧跨过，或者落在容差内 ✓
    return (prev - price) * (last - price) <= 0 or abs(last - price) <= tol

def _cycle_text(cycle: int) -> str:
    """周期 → 中文（1分 / 5分 / 1时 / 1日 ✓）"""
    labels = {30: '30秒', 60: '1分', 120: '2分', 300: '5分', 600: '10分',
              900: '15分', 1800: '30分', 3600: '1时', 7200: '2时',
              14400: '4时', 86400: '1日', 604800: '1周'}
    return labels.get(int(cycle), f'{int(cycle)}秒')



def _decimals_from_tick(tick) -> int:
    """最小变动价位 → 小数位（实现见 `symbols.decimals_from_tick` ✓）"""
    return _symbols.decimals_from_tick(tick)


def _safe_filename(name: str, default: str = 'export.csv') -> str:
    """文件名清洗（保留扩展名；空 → 默认名）✓"""
    base = os.path.basename(str(name or '').strip()) or default
    cleaned = ''.join('_' if char in _BAD_CHARS else char for char in base)
    cleaned = cleaned.strip(' .')
    if not cleaned:
        cleaned = default
    if '.' not in cleaned:
        cleaned += '.csv'
    return cleaned[:120]


def _minibt_version() -> str:
    """当前 minibt 版本（设置 → 关于 / `--json` 用；取不到就空串 ✓）"""
    try:
        from .. import __version__ as version
        return str(version or '')
    except Exception:                                            # noqa: BLE001
        return ''


def _tick_side_by_pair(price, previous) -> str:
    """没有买卖一档时：比上一笔价高 → 买（红），低 → 卖（绿）✓"""
    try:
        if previous is None:
            return ''
        price = float(price)
        previous = float(previous)
    except (TypeError, ValueError):
        return ''
    if price > previous:
        return '买'
    if price < previous:
        return '卖'
    return ''



def _open_path(target: str) -> str:
    """用系统默认程序打开文件 / 文件夹（Qt → QDesktopServices ✓）

    Returns:
        ``''`` = 成功；否则是错误描述
    """
    errors = []
    try:                                     # 1) Qt（desk 常驻环境 ✓）
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
        # ★ http(s) 是网址，必须用 QUrl(url) 而不是 fromLocalFile（否则浏览器不打开）
        is_url = str(target).startswith(('http://', 'https://'))
        parsed = QUrl(target) if is_url else QUrl.fromLocalFile(target)
        if QDesktopServices.openUrl(parsed):
            return ''
        errors.append('QDesktopServices 返回 False')
    except Exception as error:               # noqa: BLE001
        errors.append(repr(error))
    try:                                     # 2) 系统命令
        if os.name == 'nt':
            os.startfile(target)
            return ''
        import subprocess
        opener = 'open' if sys.platform == 'darwin' else 'xdg-open'
        subprocess.Popen([opener, target], close_fds=True)
        return ''
    except Exception as error:               # noqa: BLE001
        errors.append(repr(error))
    return '；'.join(errors[-2:])



def account_fingerprint(values: dict[str, Any]) -> tuple:
    """天勤**账户指纹**：`(天勤用户名, 期货公司, 资金账号)` ✓

    * 天勤用户名（`TqAuth`）决定"模拟账户"身份（`TqKq` 跟随用户名）；
    * `broker_id + account_id` 决定"实盘账户"身份；
    * 只登录模拟 → 实盘部分是空串。

    判定规则（用户 2026-11-05 确认）：**任一段不同**就算"换了账户"
    （例如原来只有模拟、现在加了实盘 → 不同 ✓）。
    """
    values = values or {}
    username = str(values.get('username') or '').strip()
    if not bool(values.get('real')):
        return (username, '', '')
    return (username,
            str(values.get('broker') or '').strip(),
            str(values.get('account') or '').strip())

def account_fp_label(fp: tuple) -> str:
    """指纹 → 人话（「模拟 u」/「模拟 u + 实盘 B/A」）✓"""
    username, broker, code = (list(fp) + ['', '', ''])[:3]
    if not username:
        return '未连接'
    text = f'模拟 {username}'
    if broker or code:
        text += f' + 实盘 {broker}/{code}'.rstrip('/')
    return text

def _watch_symbols(watch: dict[str, Any] = None) -> list[str]:
    """「收藏 + 各分组手动加入」里**可订阅在线行情**的合约 ✓

    本地收藏里的在线合约仍保留；本地 CSV 裸名（`l2609_60`）跳过，
    不进入首页报价 / spark 订阅。
    """
    watch = watch or {}
    symbols: list[str] = list(watch.get('favorites') or [])
    symbols.extend(watch.get('localFavorites') or [])
    for items in (watch.get('pins') or {}).values():
        symbols.extend(items or [])
    for group in watch.get('groups') or []:
        symbols.extend(group.get('symbols') or [])
    return [str(item) for item in dict.fromkeys(symbols)
            if item and _is_online_symbol(str(item))]


def _attach_indicator_errors(payload: dict, errors, selected=None) -> None:
    """A6：把指标错误随补丁下发（前端图例显示失败行 + 可重试 ✓）"""
    if not isinstance(payload, dict):
        return
    failed = {str(key): str(message) for key, message in (errors or {}).items()
              if key and message}
    if not failed:
        payload.pop('errors', None)
        payload.pop('errorParams', None)
        return
    payload['errors'] = failed
    params_map: dict[str, dict] = {}
    for entry in selected or []:
        if not isinstance(entry, dict):
            continue
        key = str(entry.get('key') or '')
        if not key:
            continue
        raw, _uid = _indicator_split(key)
        params = dict(entry.get('params') or {})
        for alias in (key, raw, raw.upper(), key.split('#', 1)[0],
                      str(entry.get('source') or '')):
            if alias:
                params_map.setdefault(alias, params)
                params_map.setdefault(alias.upper(), params)
    payload['errorParams'] = {
        key: dict(params_map.get(key)
                  or params_map.get(key.upper())
                  or params_map.get(key.split(':', 1)[0])
                  or {})
        for key in failed
    }


def _as_params(value) -> dict[str, Any]:
    """参数统一成 dict ✓

    前端有两条路：``{'length': 20}``（dict）和目录里的**参数表**
    ``[{'name': 'length', 'default': 20, 'type': 'int'}, …]``（list）——
    后者直接喂 ``dict()`` 会炸 ``dictionary update sequence element #0
    has length 4; 2 is required``（用户实测的 bug ✗），这里两种都吃 ✓
    """
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, (list, tuple)):
        out: dict[str, Any] = {}
        for item in value:
            if isinstance(item, dict) and item.get('name') is not None:
                out[str(item['name'])] = item.get('default')
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                out[str(item[0])] = item[1]
        return out
    return {}


def _apply_overlay_override(payload: dict, selected: list) -> None:
    """把用户选的「主图 / 副图」覆盖到指标线条上 ✓"""
    items = payload.get('items') or []
    if not items:
        return
    overrides = {}
    for entry in selected or []:
        value = entry.get('overlay')
        if value is not None:
            overrides[str(entry.get('key') or '')] = bool(value)
    if not overrides:
        return
    for item in items:
        source = str(item.get('source') or '')
        item_key = str(item.get('key') or '')
        if item_key in overrides:
            item['overlay'] = overrides[item_key]
        elif source in overrides:
            item['overlay'] = overrides[source]


def resolve_desk_html(candidates=None) -> str:
    """找 desk 宿主页（``desk.html``）——**找不到就返回第一个候选**（报错信息用 ✓）

    顺序：仓库内路径 → 已安装 ``pylightcharts/js/`` → ``~/.minibt/desk/``。
    这样 minibt 是 editable（仓库）还是 PyPI 安装（site-packages）都能用。
    """
    if candidates is None:
        repo = os.path.join(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))), 'pylightcharts',
            'js', 'desk.html')
        candidates = [repo]
        try:
            import importlib.util as _util
            spec = _util.find_spec('pylightcharts')
            if spec is not None and spec.origin:
                candidates.append(os.path.join(
                    os.path.dirname(spec.origin), 'js', 'desk.html'))
        except Exception:                                        # noqa: BLE001
            ...
        candidates.append(os.path.join(os.path.expanduser('~'), '.minibt',
                                       'desk', 'desk.html'))
    for path in candidates:
        if os.path.isfile(path):
            return path
    return candidates[0] if candidates else ''


def _notify_subtitle(notify_mod, cwd: str, status: str) -> str:
    """桌面提醒的副标题：`<目录名> · <状态>`（Zed 同款 ✓）"""
    try:
        return notify_mod.notice_subtitle(cwd, status)
    except Exception:                                         # noqa: BLE001
        return status


def qt_argv(argv=None) -> list:
    """给 ``QApplication`` 用的 argv（**必须非空** ✓）

    ``QApplication([])`` 会让 QtWebEngine 报
    ``Argument list is empty, the program name is not passed to QCoreApplication``
    （Chromium 的 ``base::CommandLine`` 拿不到程序名）→ 页面渲染不出来。
    这里保证至少有一个程序名。
    """
    items = list(sys.argv if argv is None else argv)
    items = [str(item) for item in items if item is not None]
    return items or ['minibt-desk']


def _pick_strategy_class(strategies, wanted: str = ''):
    """一个文件有多个 Strategy 时按名字选（08 多策略示例 ✓）"""
    wanted = str(wanted or '').strip()
    if wanted:
        for item in strategies or []:
            if str(getattr(item, '__name__', '') or '') == wanted:
                return item
    return (strategies or [None])[0]


_INDICATOR_STYLE_FIELDS = (
    'overlay', 'color', 'lineWidth', 'lineStyle', 'visible',
    'priceLine', 'priceLabel', 'crosshairMarker',
)


def _apply_indicator_styles(payload: dict, selected: list) -> None:
    """把布局 / 用户设置里的样式（颜色 / 线宽 / 显隐 / 主副图）套到线条 ✓"""
    items = payload.get('items') or []
    if not items:
        return
    styles = {}
    for entry in selected or []:
        key = str(entry.get('key') or '')
        if not key:
            continue
        style = {name: entry[name] for name in _INDICATOR_STYLE_FIELDS
                 if name in entry and entry.get(name) is not None}
        if style:
            styles[key] = style
    if not styles:
        return
    for item in items:
        source = str(item.get('source') or '')
        # 线条 key 优先；布局里多线指标每根线的颜色可能不同 ✓
        style = (styles.get(str(item.get('key') or ''))
                 or styles.get(source))
        if not style:
            continue
        for name, value in style.items():
            item[name] = value


def build_fingerprint(desk_html: str = '') -> str:
    """这次运行用的**代码 / 前端版本**（启动时写进运行日志 ✓）

    排查「改了没生效」最省事的一行：
    ``minibt 1.3.5 @ <minibt 目录> · pylightcharts <目录> · desk.js v=xxxx``
    —— Python 模块是启动时导入的、前端 bundle 也是页面加载时抓的，
    **改了代码必须重启 desk / 刷新页面**（这里是判断「是不是旧进程」的指纹 ✓）。
    """
    parts = []
    try:
        import minibt as _minibt
        parts.append(f'minibt {getattr(_minibt, "__version__", "?")}'
                     f' @ {os.path.dirname(os.path.abspath(_minibt.__file__))}')
    except Exception:                                            # noqa: BLE001
        parts.append('minibt ?')
    try:
        # 不 import pylightcharts（它的包 __init__ 会拉 pandas / matplotlib，
        # 实测首屏 ready 前多花 ~800ms ✗）→ 只用 find_spec 取路径 ✓
        import importlib.util as _util
        spec = _util.find_spec('pylightcharts')
        if spec is not None and spec.origin:
            parts.append('pylightcharts @ '
                         f'{os.path.dirname(os.path.abspath(spec.origin))}')
    except Exception:                                            # noqa: BLE001
        ...
    version = ''
    try:
        import re as _re
        with open(desk_html or resolve_desk_html(), encoding='utf-8') as handle:
            found = _re.search(r'desk\.js\?v=([\w.-]+)', handle.read())
        if found:
            version = found.group(1)
    except Exception:                                            # noqa: BLE001
        ...
    parts.append(f'desk.js v={version or "?"}（{desk_html or resolve_desk_html()}）')
    return ' · '.join(parts)


_PROCESS_START = time.perf_counter()
TICK_MS = 500
TZ_HOURS = int(os.environ.get('MINIBT_DESK_TZ', '8') or 8)


HOME_FUTURES_INDICES = (
    ('KQ.m@CFFEX.IF', '沪深'),
    ('KQ.m@CFFEX.IC', '中证'),
    ('KQ.m@CFFEX.IH', '上证'),
    ('KQ.m@CFFEX.IM', 'IM'),
)

HOME_FUTURES_WATCH = (
    ('KQ.m@SHFE.rb', '螺纹钢'),
    ('KQ.m@DCE.i', '铁矿石'),
    ('KQ.m@DCE.jm', '焦煤'),
    ('KQ.m@SHFE.cu', '沪铜'),
    ('KQ.m@SHFE.au', '沪金'),
    ('KQ.m@CFFEX.IF', '沪深300'),
    ('KQ.m@INE.sc', '原油'),
    ('KQ.m@DCE.m', '豆粕'),
    ('KQ.m@CFFEX.T', '十年国债'),
    ('KQ.m@SHFE.ag', '沪银'),
    ('KQ.m@CZCE.MA', '甲醇'),
    ('KQ.m@DCE.pp', '聚丙烯'),
)

#: 首页「全球市场」面板（Yahoo）：`(分组名, (desk 代码, …))` ✓
#: 代码与名字在 `global_market.GLOBAL_GROUPS` / `INSTRUMENTS` 里定义
def _home_global_groups():
    try:
        from .global_market import GLOBAL_GROUPS, INSTRUMENTS
    except Exception:                                        # noqa: BLE001
        return ()
    return tuple(
        (name, tuple((symbol, str((INSTRUMENTS.get(symbol) or {})
                                  .get('name') or symbol))
                     for symbol in symbols))
        for name, symbols in GLOBAL_GROUPS)


HOME_CRYPTO_INDICES = (
    ('BINANCE.BTCUSDT', 'BTC/USDT'),
    ('BINANCE.ETHUSDT', 'ETH/USDT'),
    ('BINANCE.SOLUSDT', 'SOL/USDT'),
    ('BINANCE.BNBUSDT', 'BNB/USDT'),
)

HOME_STOCK_INDICES = (
    ('SSE.000300', '沪深300'),
    ('SZSE.399001', '深证成指'),
    ('SSE.000001', '上证指数'),
    ('SZSE.399006', '创业板指'),
)

HOME_STOCK_WATCH = (
    ('SSE.600519', '贵州茅台'),
    ('SZSE.000858', '五粮液'),
    ('SSE.601318', '中国平安'),
    ('SZSE.300750', '宁德时代'),
    ('SSE.600036', '招商银行'),
    ('SZSE.000333', '美的集团'),
    ('SSE.601899', '紫金矿业'),
    ('SSE.600900', '长江电力'),
)


def _write_export(name: str, text: str,
                  encoding: str = 'utf-8-sig') -> str | None:
    """写到 ``~/.minibt/exports/``；重名自动加序号（不覆盖上次的 ✓）"""
    try:
        from . import app as _app
        exports_dir = getattr(_app, 'EXPORTS_DIR', os.path.join(os.path.expanduser('~'), '.minibt', 'exports'))
        os.makedirs(exports_dir, exist_ok=True)
        path = os.path.join(exports_dir, name)
        stem, ext = os.path.splitext(path)
        index = 2
        while os.path.exists(path):
            path = f'{stem}_{index}{ext}'
            index += 1
        with open(path, 'w', encoding=encoding, newline='') as handle:
            handle.write(text)
        return path
    except OSError as error:
        print(f'[desk] 导出失败: {error!r}')
        return None


_PICK_LOCK = threading.Lock()


def _tk_choose_directory_impl(title: str = '选择文件夹',
                         start: str = '') -> str:
    """用 tkinter 弹**系统**文件夹选择框（Qt 壳没注入 picker 时的兜底 ✓）

    浏览器壳 / VS Code 扩展里 Python 进程依然在本机跑 → 弹 Windows / macOS
    原生框，用户**不用手输路径**（用户要求 ✓）。
    """
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:                                            # noqa: BLE001
        return ''
    folder = ''
    with _PICK_LOCK:
        root = None
        try:
            root = tk.Tk()
            root.withdraw()
            try:
                root.attributes('-topmost', True)
            except Exception:                                    # noqa: BLE001
                ...
            folder = filedialog.askdirectory(
                parent=root, title=title or '选择文件夹',
                initialdir=start or os.path.expanduser('~'),
                mustexist=True)
        except Exception:                                        # noqa: BLE001
            folder = ''
        finally:
            try:
                root.destroy()          # type: ignore[union-attr]
            except Exception:                                    # noqa: BLE001
                ...
    return str(folder or '')

def _tk_choose_file_impl(title: str = '选择文件',
                         start: str = '') -> str:
    """tkinter 弹**系统文件**选择框（Qt 壳没注入 `pick_file` 时的兜底 ✓）"""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:                                            # noqa: BLE001
        return ''
    picked = ''
    with _PICK_LOCK:
        root = None
        try:
            root = tk.Tk()
            root.withdraw()
            try:
                root.attributes('-topmost', True)
            except Exception:                                    # noqa: BLE001
                ...
            picked = filedialog.askopenfilename(
                parent=root, title=title or '选择文件',
                initialdir=start or os.path.expanduser('~'),
                filetypes=[('PI 会话', '*.json *.jsonl'),
                           ('所有文件', '*.*')])
        except Exception:                                        # noqa: BLE001
            picked = ''
        finally:
            try:
                root.destroy()           # type: ignore[union-attr]
            except Exception:                                    # noqa: BLE001
                ...
    return str(picked or '')


def _tk_save_file_impl(title: str = '保存文件',
                       default_name: str = '',
                       start: str = '') -> str:
    """tkinter 弹**系统另存为**框（导出单个会话 ✓）"""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:                                            # noqa: BLE001
        return ''
    picked = ''
    with _PICK_LOCK:
        root = None
        try:
            root = tk.Tk()
            root.withdraw()
            try:
                root.attributes('-topmost', True)
            except Exception:                                    # noqa: BLE001
                ...
            picked = filedialog.asksaveasfilename(
                parent=root, title=title or '保存文件',
                initialdir=start or os.path.expanduser('~'),
                initialfile=default_name or '',
                defaultextension='.json',
                filetypes=[('PI 会话', '*.json'), ('所有文件', '*.*')])
        except Exception:                                        # noqa: BLE001
            picked = ''
        finally:
            try:
                root.destroy()           # type: ignore[union-attr]
            except Exception:                                    # noqa: BLE001
                ...
    return str(picked or '')


def _write_export_binary_impl(name: str, data: bytes) -> str | None:
    """二进制写 `~/.minibt/exports/`（截图 PNG 用；重名自动加序号 ✓）"""
    try:
        from . import app as _app
        exports_dir = getattr(_app, 'EXPORTS_DIR', os.path.join(os.path.expanduser('~'), '.minibt', 'exports'))
        os.makedirs(exports_dir, exist_ok=True)
        path = os.path.join(exports_dir, name)
        stem, ext = os.path.splitext(path)
        index = 2
        while os.path.exists(path):
            path = f'{stem}_{index}{ext}'
            index += 1
        with open(path, 'wb') as handle:
            handle.write(data)
        return path
    except OSError as error:
        print(f'[desk] 截图保存失败: {error!r}')
        return None


def imported_indicator_entries_impl(module) -> list[dict[str, str]]:
    """文件里**从 `minibt.indicators` 导入**、且指标目录里有的指标类 ✓

    用户 2026-11-02 实测：`tutorials/basic/btplot.py` 里只有

        from minibt.indicators.tradingview import UT_Bot_Alerts
        LocalDatas.test.kline.tradingview.UT_Bot_Alerts().btplot()

    —— 指标是在 `__main__` 里**现算**的，文件里**没有定义**任何
    `BtIndicator` 子类 / 函数 → desk 的「加到图表」按文件扫描自然找不到，
    只提示「没有可用的指标」✗。这里把「导入进来的指标类」也认了：
    名字在指标目录里（TradingView 组 `tv:<类名>`）就直接加到图表 ✓
    """
    if module is None:
        return []
    try:
        from . import indicator_catalog as _cat
        catalog = _cat.catalog()
    except Exception:                                        # noqa: BLE001
        return []
    by_name: dict[str, str] = {}
    for item in catalog or []:
        key = str(item.get('key') or '')
        if not key.startswith('tv:'):
            continue
        by_name[key.split(':', 1)[1]] = key
    if not by_name:
        return []
    out: list[dict[str, str]] = []
    seen: set = set()
    try:
        import minibt as _root
    except Exception:                                        # noqa: BLE001
        _root = None
    for attr in dir(module):
        try:
            obj = getattr(module, attr, None)
        except Exception:                                    # noqa: BLE001
            continue
        if not isinstance(obj, type):
            continue
        name = str(getattr(obj, '__name__', '') or '')
        if not name or name in seen:
            continue
        # 只认**从 minibt.indicators 导入**的（`from minibt import *` 里那些
        # `Bt` / `Strategy` / `KLine` 不算 ✓）
        origin = str(getattr(obj, '__module__', '') or '')
        if not origin.startswith('minibt.indicators'):
            continue
        # ★ 框架自己导出的类（`from minibt import *` 带进来的
        #   `RollingVolumeProfile` / `TradingView` …）不算「文件里的指标」，
        #   否则双击一个只 import 的文件会自动加一堆框架类 ✗（2026-11-08）
        if _root is not None and getattr(_root, name, None) is obj:
            continue
        key = by_name.get(name)
        if not key:
            continue
        seen.add(name)
        out.append({'name': name, 'key': key})
        if len(out) >= 3:
            break
    return out


def strategy_choices_impl(strategies) -> list[dict[str, str]]:
    """一个文件里的多个 `Strategy` → 弹窗选项（类名 + docstring 首行）✓

    以前「加到图表」**默认用第一个** Strategy（`_pick_strategy_class` 的兜底），
    像 `tutorials/basic/live_trading_modes.py`（CCIStrategy / CMOStrategy）这种
    多策略文件就只能加到第一个，用户没法选 ✗（2026-11-02 用户要求）。
    """
    out: list[dict[str, str]] = []
    for item in strategies or []:
        name = str(getattr(item, '__name__', '') or '')
        if not name:
            continue
        doc = ''
        try:
            text = str(getattr(item, '__doc__', '') or '').strip()
            if text:
                doc = text.splitlines()[0].strip()[:80]
        except Exception:                                    # noqa: BLE001
            doc = ''
        out.append({'name': name, 'doc': doc})
    return out


def _attach_indicator_params_impl(payload: dict, selected: list) -> None:
    """给指标补丁里的每条线补上 `params` 与 `source`（图例 ⚙ 用 ✓）

    * 内置（`MA` / `MACD`…）：线条 key 形如 `MA20` / `MACD_DIF`
    * 目录（`pta_sma`）：线条 key 形如 `pta_sma:sma`
    * 个人（`pi:cat/fn`）：`pi:cat/fn:label`
    """
    items = payload.get('items') or []
    if not items:
        return

    def base_key(value: str) -> str:
        text = str(value or '')
        lower = text.lower()
        if lower.startswith('tv:'):
            return ':'.join(text.split(':')[:2]).lower()
        if lower.startswith('pi:'):
            return (text.rsplit(':', 1)[0]
                    if text.count(':') >= 2 else text).lower()
        return text.split(':', 1)[0].strip().lower()

    entries = {}
    by_uid = {}
    for entry in selected or []:
        key = str(entry.get('key') or '')
        if key:
            entries[key] = entry
            _base, uid = _indicator_split(key)
            if uid:
                by_uid[(base_key(_base), uid)] = entry
    from . import indicator_catalog as _cat
    from . import personal as _pi

    # 目录 schema 拿不到时（`pi:` 个人指标）→ 用 personal.scan 里的参数表 ✓
    personal_schema = None
    if any(key.startswith('pi:') for key in entries):
        try:
            personal_schema = {entry['key']: entry.get('params') or []
                               for entry in _pi.scan('indicator')}
        except Exception:                                        # noqa: BLE001
            personal_schema = {}

    ordered = sorted(entries, key=len, reverse=True)   # 长 key 优先 ✓
    catalog_map = None
    for item in items:
        line_key, item_uid = _indicator_split(
            str(item.get('key') or ''))
        params = None
        source = ''
        if item_uid:
            entry = by_uid.get((base_key(line_key), item_uid))
            if entry is not None:
                source = str(entry.get('key') or '').split('#', 1)[0]
                params = dict(entry.get('params') or {})
        for key in ordered if params is None else []:
            entry = entries[key]
            tail = line_key[len(key):]
            matched = (
                line_key == key                        # noqa: PIE810
                or line_key.startswith(key + ':')      # pta_sma:sma / pi:…
                or line_key.startswith(key + '_')      # MACD_DIF / BOLL_UP
                or (line_key.startswith(key) and tail[:1].isdigit())
            )                                          # MA30 / RSI14 / BOLL20
            if matched:
                source = key
                params = dict(entry.get('params') or {})
                break
        if params is None:
            continue
        # ★ 设置面板要有输入框：把目录默认值补上（用户没显式改过时 ✓）
        if catalog_map is None:
            try:
                catalog_map = _cat.catalog_index()
            except Exception:                                    # noqa: BLE001
                catalog_map = {}
        schema = (catalog_map.get(source) or {}).get('params') or []
        if not schema and personal_schema:
            schema = personal_schema.get(source) or []
        defaults = {param['name']: param['default'] for param in schema}
        meta = {param['name']: {key: param[key] for key in
                                ('type', 'min', 'max', 'step')
                                if key in param}
                for param in schema}
        item['params'] = {**defaults, **params}
        item['paramMeta'] = meta
        item['source'] = source
