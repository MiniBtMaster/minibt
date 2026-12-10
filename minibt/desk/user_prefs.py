"""desk 的用户偏好：**指标收藏** + **指标模板**（持久化到 JSON）。

```
~/.minibt/desk_user_prefs.json
{
  "favorites": ["pta_macd", "pta_adx"],          // ★ 收藏的指标（key）
  "strategies": ["pi:my_strats/MyStrategy"],      // ★ 收藏的策略
  "templates": [
    {"key": "t1", "name": "pta_adx", "items": [{"key": "pta_adx", "params": {}}]}
  ]
}
```

* 模板 = **一组指标**（`items`），应用时**替换**当前图上的指标（同 miniqt）；
* 写坏了只是回到空偏好，不影响启动 ✓。
"""
from __future__ import annotations

import json
import os
import threading
from typing import Any

#: 偏好文件（和别的 desk 数据放一起 ✓）
#:
#: ★ 可用环境变量 ``MINIBT_DESK_PREFS`` 覆盖（测试 / 多实例隔离用）：
#:   以前只能写死 ``~/.minibt/desk_user_prefs.json`` → pytest 里的指标参数
#:   会被写进**用户真实偏好**，下一个用例又读回来（`MA` 默认值从 20 变成
#:   10 就是这么来的 ✗），也会把测试数据留在用户配置里。
PREFS_FILE = os.environ.get('MINIBT_DESK_PREFS') or os.path.join(
    os.path.expanduser('~'), '.minibt', 'desk_user_prefs.json')


def _empty() -> dict[str, Any]:
    """空偏好（结构固定，前端不用判空 ✓）"""
    return {'favorites': [], 'strategies': [], 'templates': [],
            'layouts': [], 'settings': {}, 'exports': [], 'login': {},
            'watch': _clean_watch({}),
            'session': {'tabs': [], 'at': ''}}


#: 登录信息里允许存的字段（期货 / 股票各一套 ✓）
LOGIN_FIELDS = {
    # ★ 天勤用户名 / 是否实盘 / 期货公司 / 资金账号 → **总是记住**；
    #   密码只在勾「记住密码」时存；**交易密码永不保存**（用户 2026-11-05 ✓）
    'futures': ('username', 'remember', 'real', 'broker', 'account',
                'auto_login'),
    'stocks': ('host', 'port', 'trade', 'trd_env', 'trd_market'),
    # 加密行情：**没有账号密码**（公开接口）→ 只记市场 / 代理 ✓
    'crypto': ('exchanges', 'markets', 'proxy'),
    # 国内期货柜台（CTP）：前置 / 经纪商 / 账号 / 流文件目录；
    # 密码只在「记住密码」时存（同天勤 ✓）
    'ctp': ('front', 'trade', 'trade_front', 'app_id', 'auth_code',
            'broker_id', 'user_id', 'flow_dir', 'remember'),
    # 股票柜台交易（XTP，openctp CTPAPI 兼容）：只记连接参数，密码按 remember ✓
    'xtp': ('profile', 'trade_front', 'front', 'broker_id', 'user_id',
            'flow_dir', 'exchange_map', 'app_id', 'auth_code', 'remember'),
}


def _clean_login(raw: Any) -> dict[str, Any]:
    """只留白名单字段；**密码只在 `remember` 为真时才存** ✓"""
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    for kind, fields in LOGIN_FIELDS.items():
        block = raw.get(kind)
        if not isinstance(block, dict):
            continue
        values = {name: block.get(name) for name in fields
                  if block.get(name) not in (None, '')}
        # 记住密码 → 才把（登录）密码写进去；交易密码**一律不落盘** ✓
        if kind in ('futures', 'ctp', 'xtp') and values.get('remember')                 and block.get('password'):
            values['password'] = str(block.get('password'))
        if block.get('password_in_keyring'):
            values['password_in_keyring'] = True
        if kind == 'futures':
            values.pop('trade_password', None)   # 老文件里残留也丢掉 ✓
        if values:
            out[kind] = values
    return out


def login_file() -> str:
    """登录信息的独立文件（**和偏好文件同目录** ✓）

    用户 2026-11-05：第一次打开 desk 登录框有上次的数据，第二次就没了 ✗
    → 登录信息以前存在 `desk_user_prefs.json` 的 `login` 里，
      任何一次"整份重写"（换版本 / 别的设置写入 / 文件损坏回空）
      都会把它连带清掉。现在**单独存一个文件**，并保留旧位置的迁移 ✓
    """
    folder = os.path.dirname(PREFS_FILE)
    return os.path.join(folder or os.path.expanduser('~'), 'desk_login.json')


def _read_login_file() -> dict[str, Any]:
    try:
        with open(login_file(), encoding='utf-8') as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_login_file(data: dict[str, Any]) -> bool:
    try:
        text = json.dumps(_clean_login(data), ensure_ascii=False, indent=2)
    except (TypeError, ValueError):
        return False
    with _LOCK:
        try:
            path = login_file()
            folder = os.path.dirname(path)
            if folder:
                os.makedirs(folder, exist_ok=True)
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write(text)
            return True
        except OSError:
            return False


def login() -> dict[str, Any]:
    """记住的登录信息（**独立文件优先**，旧文件里有就迁移过来 ✓）

    密码优先从系统钥匙串读取（见 :mod:`minibt.desk.credentials`）；
    老版本明文密码会在第一次读取时**自动迁移**到钥匙串 ✓
    """
    values = _clean_login(_read_login_file())
    if values:
        return _with_keyring(values)
    legacy = _clean_login(load().get('login'))
    if legacy:
        _write_login_file(legacy)          # 老版本存在 prefs 里 → 迁过来 ✓
        return _with_keyring(_clean_login(_read_login_file()) or legacy)
    return legacy


#: 可重入锁（`set_setting` 持锁时还要调 `save()`，用 Lock 会自锁死 ✗）
_LOCK = threading.RLock()


#: 布局里每个指标要保留的样式字段（颜色 / 线宽 / 线型 / 显隐 / 主副图 ✓）
LAYOUT_INDICATOR_STYLE_KEYS = (
    'overlay', 'color', 'lineWidth', 'lineStyle', 'visible',
    'priceLine', 'priceLabel', 'crosshairMarker',
)


def clean_layout_indicator(entry: Any) -> dict[str, Any]:
    """布局里的单个指标 → 只保留 key / params / 样式 ✓"""
    if not isinstance(entry, dict) or not entry.get('key'):
        return {}
    out: dict[str, Any] = {
        'key': str(entry.get('key')),
        'params': dict(entry.get('params') or {}),
    }
    for name in LAYOUT_INDICATOR_STYLE_KEYS:
        if name in entry and entry.get(name) is not None:
            out[name] = entry[name]
    return out


#: 布局作用域：本地图表 / 实时看盘。两者互不混用 ✓
LAYOUT_SCOPES = ('realtime', 'local')


def _layout_scope(value: Any = None, cells: Any = None) -> str:
    """规范化布局作用域；旧布局没有 scope 时按合约名粗略迁移。"""
    scope = str(value or '').strip().lower()
    if scope in LAYOUT_SCOPES:
        return scope
    # 旧记录：本地 CSV 名称通常没有交易所前缀（pp2609_60），实时合约带点
    # （SHFE.ag2612）；没有可判断信息时默认实时。
    symbols = [str(cell.get('symbol') or '') for cell in (cells or [])
               if isinstance(cell, dict)]
    if symbols and all('.' not in symbol for symbol in symbols):
        return 'local'
    return 'realtime'


def load() -> dict[str, Any]:
    try:
        with open(PREFS_FILE, encoding='utf-8') as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return _empty()
    except (OSError, ValueError):
        return _empty()
    if not isinstance(data, dict):
        return _empty()
    favorites = [str(item) for item in (data.get('favorites') or [])
                 if isinstance(item, str)]
    strategies = [str(item) for item in (data.get('strategies') or [])
                  if isinstance(item, str)]
    templates = []
    for item in data.get('templates') or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get('name') or '').strip()
        if not name:
            continue
        entries = []
        for entry in item.get('items') or []:
            if not isinstance(entry, dict):
                continue
            key = str(entry.get('key') or '').strip()
            if not key:
                continue
            entries.append(
                {'key': key, 'params': dict(entry.get('params') or {})})
        if not entries:
            continue
        templates.append({'key': str(item.get('key') or name),
                          'name': name, 'items': entries})
    layouts = []
    for item in data.get('layouts') or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get('name') or '').strip()
        if not name:
            continue
        cells = []
        for cell in item.get('cells') or []:
            if not isinstance(cell, dict):
                continue
            symbol = str(cell.get('symbol') or '').strip()
            if not symbol:
                continue
            indicators = []
            for entry in cell.get('indicators') or []:
                cleaned = clean_layout_indicator(entry)
                if cleaned:
                    indicators.append(cleaned)
            clean = {'symbol': symbol, 'indicators': indicators}
            strategy = cell.get('strategy')
            if isinstance(strategy, dict) and (
                    strategy.get('path') or strategy.get('name')):
                clean['strategy'] = {
                    'name': str(strategy.get('name') or ''),
                    'path': str(strategy.get('path') or ''),
                }
            cells.append(clean)
        if not cells:
            continue
        layouts.append({
            'key': str(item.get('key') or name), 'name': name,
            'favorite': bool(item.get('favorite')),
            'scope': _layout_scope(item.get('scope') or item.get('local'),
                                   cells),
            'cols': int(item.get('cols') or 1), 'rows': int(item.get('rows') or 1),
            'cycle': int(item.get('cycle') or 60), 'cells': cells,
        })
    values = data.get('settings')
    exports = []
    for item in data.get('exports') or []:
        if not isinstance(item, dict):
            continue
        path = str(item.get('path') or '').strip()
        if not path:
            continue
        exports.append({'path': path, 'name': str(item.get('name') or ''),
                        'rows': int(item.get('rows') or 0),
                        'at': str(item.get('at') or '')})
    return {'favorites': favorites, 'strategies': strategies,
            'templates': templates, 'layouts': layouts,
            'settings': dict(values) if isinstance(values, dict) else {},
            'exports': exports[:EXPORT_LIMIT],
            'login': _clean_login(data.get('login')),
            'watch': _clean_watch(data.get('watch')),
            'session': _clean_session(data.get('session'))}


def save(data: dict[str, Any]) -> bool:
    payload = {
        'favorites': [str(item) for item in (data.get('favorites') or [])],
        'strategies': [str(item) for item in (data.get('strategies') or [])],
        'templates': list(data.get('templates') or []),
        'layouts': list(data.get('layouts') or []),
        'settings': dict(data.get('settings') or {}),
        'exports': list(data.get('exports') or [])[:EXPORT_LIMIT],
        'login': _clean_login(data.get('login')),
        'watch': _clean_watch(data.get('watch')),
    }
    session = _clean_session(data.get('session'))
    if session.get('tabs'):
        payload['session'] = session
    try:
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    except (TypeError, ValueError):
        return False
    with _LOCK:
        try:
            folder = os.path.dirname(PREFS_FILE)
            if folder:
                os.makedirs(folder, exist_ok=True)
            with open(PREFS_FILE, 'w', encoding='utf-8') as handle:
                handle.write(text)
            return True
        except OSError:
            return False


# ---------------------------------------------------------------- 自选
#: 「收藏 / 自选分组」的持久化（以前只在 localStorage → 重启就丢 ✗）
WATCH_LIMIT = 200


def _clean_watch(raw: Any) -> dict[str, Any]:
    """收藏 + 自建分组 + pins（手动加入内置分组的合约）✓"""
    out: dict[str, Any] = {'favorites': [], 'groups': [], 'pins': {}}
    if not isinstance(raw, dict):
        return out
    favorites = [str(item) for item in (raw.get('favorites') or [])
                 if isinstance(item, (str, int)) and str(item).strip()]
    out['favorites'] = list(dict.fromkeys(favorites))[:WATCH_LIMIT]
    groups = []
    for item in raw.get('groups') or []:
        if not isinstance(item, dict):
            continue
        group_id = str(item.get('id') or '').strip()
        label = str(item.get('label') or '').strip()
        if not group_id or not label:
            continue
        symbols = [str(symbol) for symbol in (item.get('symbols') or [])
                   if str(symbol).strip()]
        groups.append({'id': group_id, 'label': label,
                       'symbols': list(dict.fromkeys(symbols))[:WATCH_LIMIT]})
    out['groups'] = groups[:60]
    pins = raw.get('pins')
    if isinstance(pins, dict):
        out['pins'] = {
            str(key): list(dict.fromkeys(
                str(item) for item in value if str(item).strip()))[:WATCH_LIMIT]
            for key, value in pins.items() if isinstance(value, list)
        }
    return out


def watch() -> dict[str, Any]:
    """收藏 / 自选分组（首页 + 行情报价共用 ✓）"""
    return dict(load().get('watch') or {})


def set_watch(payload: Any) -> dict[str, Any]:
    """整份替换（前端改完就发整份，简单可靠 ✓）"""
    value = _clean_watch(payload if isinstance(payload, dict) else {})
    with _LOCK:
        data = load()
        data['watch'] = value
        save(data)
    return value


# ------------------------------------------------------------------ 登录


def _login_identity(block: dict[str, Any]) -> str:
    """keyring 条目用「账号」区分（期货 username / 柜台 user_id）✓"""
    for key in ('username', 'user_id', 'account', 'user'):
        value = str((block or {}).get(key) or '').strip()
        if value:
            return value
    return 'default'


def _with_keyring(data: dict[str, Any]) -> dict[str, Any]:
    """把 keyring 里的密码补进来；旧明文密码顺手迁移到 keyring ✓"""
    from . import credentials
    changed = False
    for kind, block in list((data or {}).items()):
        if not isinstance(block, dict):
            continue
        identity = _login_identity(block)
        if block.get('password_in_keyring') and not block.get('password'):
            password = credentials.load(kind, identity)
            if password:
                block['password'] = password
            continue
        plain = block.get('password')
        if (plain and credentials.available()
                and credentials.store(kind, identity, plain)):
            block['password_in_keyring'] = True
            # ★ 返回给 UI 的 data 保留密码；**落盘的文件**不带明文 ✓
            changed = True
    if changed:
        try:
            safe = {key: dict(value) for key, value in data.items()
                    if isinstance(value, dict)}
            for block in safe.values():
                if block.get('password_in_keyring'):
                    block.pop('password', None)
            _write_login_file(safe)
        except Exception:                                    # noqa: BLE001
            ...
    return data


def save_login(kind: str, values: dict[str, Any]) -> dict[str, Any]:
    """保存一种登录信息（期货 / 股票 / 加密 / CTP）；`remember=False` → 不存密码 ✓"""
    kind = str(kind or 'futures')
    if kind not in LOGIN_FIELDS:
        kind = 'futures'
    values = dict(values or {})
    block: dict[str, Any] = {}
    for name in LOGIN_FIELDS[kind]:
        if name in values and values[name] not in (None, ''):
            block[name] = values[name]
    if kind in ('futures', 'ctp', 'xtp'):
        from . import credentials
        identity = _login_identity(block)
        previous = (_read_login_file().get(kind) or {})
        block['remember'] = bool(values.get('remember'))
        if block['remember']:
            password = str(values.get('password') or '')
            if not password:
                # 勾了"记住密码"但这次密码框为空（只改了别的字段）→
                # 保留上次的密码（keyring 优先，其次旧文件）✓
                if previous.get('password_in_keyring'):
                    block['password_in_keyring'] = True
                    continue_password = credentials.load(kind, identity)
                    if continue_password:
                        block['password'] = continue_password
                else:
                    keep = str(previous.get('password') or '')
                    if keep:
                        password = keep
            if password:
                if credentials.available() and credentials.store(
                        kind, identity, password):
                    block['password_in_keyring'] = True
                else:
                    block['password'] = password
        if not block['remember']:
            block.pop('password', None)
            block.pop('trade_password', None)
            block.pop('password_in_keyring', None)
            if credentials.available():
                credentials.delete(kind, identity)
    # ★ 写**独立文件**（不会被"整份重写偏好"连带清掉 ✓）
    stored = _read_login_file()
    if block:
        stored[kind] = block
    else:
        stored.pop(kind, None)
    _write_login_file(stored)
    # 兼容：prefs 里也留一份（老版本 / 回滚场景能读到 ✓）
    with _LOCK:
        data = load()
        current = dict(data.get('login') or {})
        if block:
            current[kind] = block
        else:
            current.pop(kind, None)
        data['login'] = current
        save(data)
    return login()


# ------------------------------------------------------------------ 收藏
def favorites(kind: str = 'indicator') -> list[str]:
    key = 'strategies' if str(kind) == 'strategy' else 'favorites'
    return list(load().get(key) or [])


def toggle_favorite(key: str, on: bool, kind: str = 'indicator') -> list[str]:
    key = str(key or '').strip()
    field = 'strategies' if str(kind) == 'strategy' else 'favorites'
    data = load()
    items = [item for item in (data.get(field) or []) if item != key]
    if on and key:
        items.insert(0, key)
    data[field] = items
    save(data)
    return items


# ------------------------------------------------------------------ 模板
def templates() -> list[dict[str, Any]]:
    return list(load().get('templates') or [])


def save_template(name: str, items: list[dict[str, Any]],
                  key: str = '') -> dict[str, Any]:
    """新建/覆盖模板（同名视为覆盖 ✓）"""
    name = str(name or '').strip() or '未命名模板'
    entries = [{'key': str(item.get('key')), 'params': dict(item.get('params') or {})}
               for item in (items or []) if item.get('key')]
    data = load()
    current = [item for item in data.get('templates') or []
               if item.get('name') != name]
    record = {'key': str(key or name), 'name': name, 'items': entries}
    current.append(record)
    data['templates'] = current
    save(data)
    return record


def delete_template(key: str) -> bool:
    key = str(key or '')
    data = load()
    current = [item for item in data.get('templates') or []
               if str(item.get('key')) != key and str(item.get('name')) != key]
    if len(current) == len(data.get('templates') or []):
        return False
    data['templates'] = current
    return save(data)


def find_template(key: str):
    key = str(key or '')
    for item in templates():
        if str(item.get('key')) == key or str(item.get('name')) == key:
            return item
    return None


# ------------------------------------------------------------------ 布局
def layouts(scope: str | None = None) -> list[dict[str, Any]]:
    items = list(load().get('layouts') or [])
    if scope is None:
        return items
    wanted = _layout_scope(scope)
    return [item for item in items if _layout_scope(item.get('scope')) == wanted]


def save_layout(name: str, cols: int, rows: int, cycle: int,
                cells: list[dict[str, Any]], key: str = '',
                scope: str = 'realtime') -> dict[str, Any]:
    """新建/覆盖布局（同名覆盖 ✓）"""
    name = str(name or '').strip() or '未命名布局'
    entries = []
    for cell in cells or []:
        symbol = str(cell.get('symbol') or '').strip()
        if not symbol:
            continue
        entry = {
            'symbol': symbol,
            'indicators': [
                cleaned for cleaned in (
                    clean_layout_indicator(item)
                    for item in (cell.get('indicators') or [])
                    if item.get('key')
                    and not str(item.get('key')).startswith(
                        ('editor:', 'st:')))
                if cleaned],
        }
        # ★ 本地图表：把「加到图表」的策略文件也存进布局 →
        #   下次应用布局时能把策略线一起恢复 ✓
        strategy = cell.get('strategy')
        if isinstance(strategy, dict) and (
                strategy.get('path') or strategy.get('name')):
            entry['strategy'] = {
                'name': str(strategy.get('name') or ''),
                'path': str(strategy.get('path') or ''),
            }
        entries.append(entry)
    scope = _layout_scope(scope, entries)
    record = {'key': str(key or name), 'name': name, 'favorite': False,
              'scope': scope,
              'cols': max(1, int(cols)), 'rows': max(1, int(rows)),
              'cycle': int(cycle), 'cells': entries}
    data = load()
    current = [item for item in data.get('layouts') or []
               if not (item.get('name') == name
                       and _layout_scope(item.get('scope')) == scope)]
    record['favorite'] = any(
        item.get('name') == name and item.get('favorite')
        and _layout_scope(item.get('scope')) == scope
        for item in data.get('layouts') or [])
    current.append(record)
    data['layouts'] = current
    save(data)
    return record


# ------------------------------------------------------------------ 会话
#: 最多恢复多少个图表 tab（太多会拖慢启动 ✓）
SESSION_LIMIT = 12


def _clean_session(record: Any) -> dict[str, Any]:
    if not isinstance(record, dict):
        return {}
    tabs = []
    for item in (record.get('tabs') or [])[:SESSION_LIMIT]:
        if not isinstance(item, dict):
            continue
        symbol = str(item.get('symbol') or '').strip()
        if not symbol:
            continue
        layout = [str(entry) for entry in (item.get('layout') or [])
                  if str(entry).strip()][:9]
        try:
            cycle = int(item.get('cycle') or 60)
        except (TypeError, ValueError):
            cycle = 60
        tabs.append({'symbol': symbol,
                     'name': str(item.get('name') or ''),
                     'cycle': cycle,
                     'layout': layout})
    return {'tabs': tabs, 'at': str(record.get('at') or '')}


def session() -> dict[str, Any]:
    """上次退出 / 崩溃前打开的图表 tab（`{tabs, at}`）✓"""
    return _clean_session(load().get('session'))


def save_session(record: dict[str, Any]) -> dict[str, Any]:
    cleaned = _clean_session(record)
    if not cleaned.get('tabs'):
        return clear_session()
    data = load()
    data['session'] = cleaned
    save(data)
    return cleaned


def clear_session() -> dict[str, Any]:
    data = load()
    if 'session' in data:
        data.pop('session', None)
        save(data)
    return {'tabs': [], 'at': ''}


def delete_layout(key: str, scope: str | None = None) -> bool:
    key = str(key or '')
    wanted = _layout_scope(scope) if scope else None
    data = load()
    current = [item for item in data.get('layouts') or []
               if not ((str(item.get('key')) == key
                        or str(item.get('name')) == key)
                       and (wanted is None
                            or _layout_scope(item.get('scope')) == wanted))]
    if len(current) == len(data.get('layouts') or []):
        return False
    data['layouts'] = current
    return save(data)


def find_layout(key: str, scope: str | None = None):
    key = str(key or '')
    wanted = _layout_scope(scope) if scope else None
    for item in layouts():
        if str(item.get('key')) != key and str(item.get('name')) != key:
            continue
        if wanted is None or _layout_scope(item.get('scope')) == wanted:
            return item
    return None


def toggle_layout_favorite(key: str, on: bool,
                           scope: str | None = None) -> list[dict[str, Any]]:
    key = str(key or '')
    wanted = _layout_scope(scope) if scope else None
    data = load()
    for item in data.get('layouts') or []:
        if str(item.get('key')) != key and str(item.get('name')) != key:
            continue
        if wanted is not None and _layout_scope(item.get('scope')) != wanted:
            continue
        item['favorite'] = bool(on)
    save(data)
    return layouts(scope) if scope else layouts()


# ---------------------------------------------------------------- 设置
#: 允许的设置项（白名单 —— 别让前端随便塞东西 ✓）
#: 一次性迁移标记：修复"策略不交易"（用户 2026-11-22 实测）
#: 早期版本把「新K线 next」「next 运行」两个开关**默认写成 False**（当时是从
#: 策略 `config` 里抄的 minibt 回测默认值），之后一直沿用 → 图表策略一次都不
#: 交易。这里只在**两个都关着**且没迁移过时把它们打开 ✓
STRATEGY_SWITCH_MARK = 'strategy_switches_migrated'


def _migrate_strategy_switches(values: dict[str, Any]) -> bool:
    """两个开关都关着（旧 bug 的典型状态）→ 打开一次 ✓ 返回是否改动"""
    if values.get(STRATEGY_SWITCH_MARK):
        return False
    keys = ('strategy_next_on_new_bar', 'strategy_run_next')
    if any(key not in values for key in keys):
        return False
    if any(bool(values.get(key)) for key in keys):
        values[STRATEGY_SWITCH_MARK] = True
        return True
    for key in keys:
        values[key] = True
    values[STRATEGY_SWITCH_MARK] = True
    return True


SETTING_KEYS = {
    'ticket_click_orders', 'ticket_decimals', 'legend_ohlc',
    # 买卖盘**总开关**（工具栏「买卖盘」一键显示 / 隐藏布局里所有格 ✓）
    # —— 2026-11-04 去掉逐格 👁 后改成单个布尔
    'ticket_visible_on',
    # 旧版逐格记录（保留读取兼容，不再写入 ✓）
    'ticket_visible',
    'indicator_overlay_filter', 'indicator_section',
    # 「指标、衡量标准和策略」上次的位置（section + 筛选 + 指标 key + 滚动）✓
    #   —— 用户 2026-11-19：localStorage 之外再存一份（Qt webview 里偶发不可用）
    'indicator_picker_state',
    # 指标**参数**记忆（用户 2026-11-19：指标设置卡片应用后的参数要持久化）✓
    #   `{'pta_adx': {'length': 14, ...}, 'tv:X': {...}}`
    'indicator_params',
    # 通达信本地数据根目录（如 E:/new_tdx；本地图表商品搜索自动读 ✓）
    'tdx_root',
    'ticker_only_quoted',
    'watch_default_group',
    # 期货行情源优先级（`futures,ctp` = 天勤优先（默认）；`ctp,futures` = CTP 优先 ✓）
    'feed_priority_futures',
    # ---- 「设置」页（P44）：系统设置 ----
    'theme_accent',            # 主题色（默认 / blue / green / purple / orange）
    'ui_zoom',                 # 界面缩放（1.0 / 0.8 / 0.9 / 1.1 / 1.25）
    # ---- 图表设置 ----
    'chart_history',           # 期货历史长度（最多能加载多少根）
    'chart_data_length',       # 期货数据长度（初始显示 / 请求根数）
    'chart_color_up',          # 上涨颜色（'' = 默认）
    'chart_color_down',        # 下跌颜色（'' = 默认）
    'chart_color_crosshair',   # 鼠标标签（十字线标签）颜色
    'chart_crosshair_style',   # 十字线预设（classic / tradingview / native / neon / minimal）
    'position_line',           # 持仓线（所有图表；默认开 ✓）
    'order_line',              # 挂单线（所有图表；默认开 ✓）
    'watermark',               # 全图表水印（默认开 ✓）
    'watermark_mode',          # 水印内容：code / name ✓
    'symbol_search_display',   # 实时图表商品搜索：code / name ✓
    # ---- 指标 / 策略图表更新频率（设置 → 图表设置 → 指标刷新）----
    'indicator_refresh_interval_ms',  # 指标 / 策略 __init__ 更新间隔（10..3000ms）
    'indicator_custom_new_bar',       # VP / 表格只在新 K 线更新（默认关 = 按间隔）
    # 策略计算超时（秒）—— 超过就强制解除忙状态（行情 / 风控恢复）✓
    'strategy_timeout_sec',
    # ---- 交易风控（0 = 关闭该规则；默认全关，不影响现有行为 ✓）----
    'risk_enabled', 'risk_max_order_volume', 'risk_price_band_pct',
    'risk_max_orders_per_min', 'risk_max_rejects', 'risk_max_daily_loss',
    # ---- 设置页本体 / 动作（不走白名单也没关系，这里显式列出 ✓）----
    'app_theme',               # 应用主题（light / dark）
    'chart_reset',             # 恢复默认设置（前端触发一次重置 ✓）
    'dock_height',             # 底部面板高度（看盘窗口；可拖 ✓）
    # 启动时恢复上次打开的图表 tab（默认开；崩溃/重启不丢工作区 ✓）
    'restore_session',
    'dock_height_local',       # 本地图表底部面板高度（默认 1/3 ✓）
    'explorer_root',           # 资源管理器根目录（编辑器文件树 ✓）
    'explorer_recent',         # 最近打开过的目录（PI 面板下拉菜单 ✓）
    # ---- 模拟账户（设置 → 模拟账户 ✓）----
    'sim_initial_cash',        # 账户初始现金
    'sim_fee_mode',            # 手续费模式：fixed / percent
    'sim_fee_value',           # 手续费数值（每手元 / 成交额百分比）
    # ---- 运行日志输出位置（P92）----
    'log_terminal',            # 终端输出（默认开 ✓）
    'log_ui',                  # 程序内输出（日志页 / 底部面板）
    # ---- 编辑器（P127）----
    'editor_format_on_save',   # 保存时自动格式化（ruff / black ✓）
    'editor_last_file',        # 上次打开的文件（下次启动自动恢复 ✓）
    'editor_font_size',        # 编辑器字号基准（px；跟界面缩放相乘 ✓ v1.3.7）
    # ---- 终端（v1.3.7-2）----
    'terminal_shell',          # shell 命令（空 = 系统默认）
    'terminal_ai_command',     # 终端里「AI 对话」按钮执行的命令（默认 pi）
    # ---- AI 助手（v1.3.7-4：**内置**会话 + 对话，零 npm 依赖 ✓）----
    'ai_base_url',             # OpenAI 兼容地址（默认 https://api.openai.com/v1）
    'ai_model',                # 模型名（默认 gpt-4o-mini）
    'ai_api_key',              # 密钥（也认环境变量 MINIBT_AI_KEY）
    'ai_tools',                # 允许读 / 写 / 跑命令（默认开 ✓）
    'ai_max_turns',            # 一轮对话最多几次工具调用（默认 6）
    'ai_price_in',             # 输入价格（美元 / 1M tokens；空 = 用内置表）
    'ai_price_out',            # 输出价格（同上）
    'ai_context_window',       # 上下文窗口（tokens；空 = 用内置表）
    # 编辑器智提示找不到 minibt 时，用手填的路径追踪注释（默认**不启用** ✓）
    'editor_minibt_path_enabled',
    'editor_minibt_path',
    'editor_minibt_symbols',   # 额外要索引的源码目录（预留）
    # ---- PI 操控 desk（v1.3.7-26：设置页「PI 操控 desk」✓）----
    'ai_desk_allow',           # 允许 PI 操控 desk（默认开；关掉=只能看）
    'ai_desk_order',           # 允许下单 / 策略实盘（**默认关** ✓）
    'ai_mcp_bridge',           # 开本机桥（127.0.0.1；MCP / 外部程序操控 desk ✓）
    'ai_mcp_tools',            # 把外部 MCP server 的工具接进对话 ✓
    'pi_root',                 # PI 独立界面上次打开的目录（和资源管理器分开 ✓）
    'pi_pins',                 # PI 会话置顶（会话 id 列表 ✓）
    'ta_templates',            # 多套技术分析模板 `{名字: [条目]}` ✓ v1.3.7-74
    'ta_template_name',        # 当前用哪套（空 = 默认模板）
    'ta_template',             # 技术分析自定义模板（指标 + 信号 ✓ v1.3.7-73）
    'ta_badge',                # 图表右上角显示技术分析标签（默认关 ✓）
    'chart_events_all',        # 图上事件圆点：True = 全部事件（默认只画中高重要）
    'scheduler_enabled',       # 定时任务总开关（默认开；关掉=一个都不跑 ✓ v1.3.7-79）
    'pi_float_color',          # PI 悬浮球背景色（'' = 默认配色 ✓ 2026-11-08）
    # ---- 策略运行（「策略管理」弹窗里可改 ✓）----
    STRATEGY_SWITCH_MARK,
    'strategy_next_on_new_bar',  # True=只在新 K 线跑 next；False=指标算完就跑
    'strategy_run_next',         # False=只算指标、不跑 next（纯指标策略）
    'strategy_live_retry',       # 策略实盘子进程崩了是否自动重启（默认关）
}


#: 「设置 → 图表设置 → 图表配置」页的恢复默认范围（不动主题 / 模拟账户 ✓）
CHART_CONFIG_KEYS = {
    'chart_history',
    'chart_data_length',
    'chart_crosshair_style',
    'position_line',
    'order_line',
    'watermark',
    'watermark_mode',
    'symbol_search_display',
    'indicator_refresh_interval_ms',
    'indicator_custom_new_bar',
}


def reset_chart_settings() -> dict[str, Any]:
    """恢复**当前图表配置页**的默认值，不影响其它页面设置 ✓"""
    with _LOCK:
        data = load()
        values = dict(data.get('settings') or {})
        for key in CHART_CONFIG_KEYS:
            values.pop(key, None)
        # 合并前的旧键也清掉，避免 settings() 迁移又把旧值读回来 ✓
        for key in ('indicator_main_interval_ms',
                    'indicator_sub_interval_ms',
                    'indicator_custom_interval_ms'):
            values.pop(key, None)
        data['settings'] = values
        save(data)
    return values


def settings() -> dict[str, Any]:
    """偏好设置（``ticket_click_orders`` 等 ✓）"""
    data = load()
    values = data.get('settings')
    values = dict(values) if isinstance(values, dict) else {}
    # 旧版三个间隔 → 合并后的一个；取第一个有效值 ✓
    if 'indicator_refresh_interval_ms' not in values:
        for old in ('indicator_main_interval_ms',
                    'indicator_sub_interval_ms',
                    'indicator_custom_interval_ms'):
            try:
                number = int(float(values.get(old)))
            except (TypeError, ValueError):
                continue
            if number > 0:
                values['indicator_refresh_interval_ms'] = max(
                    10, min(3000, number))
                break
    if _migrate_strategy_switches(values):
        with _LOCK:
            fresh = load()
            fresh_settings = dict(fresh.get('settings') or {})
            fresh_settings.update({key: values[key] for key in
                                   ('strategy_next_on_new_bar',
                                    'strategy_run_next',
                                    STRATEGY_SWITCH_MARK) if key in values})
            fresh['settings'] = fresh_settings
            save(fresh)
    return values


def set_setting(key: str, value: Any) -> dict[str, Any]:
    """写一个设置项（白名单外的忽略）✓ 返回全部设置"""
    key = str(key or '').strip()
    if key not in SETTING_KEYS:
        return settings()
    with _LOCK:
        data = load()
        values = dict(data.get('settings') or {})
        values[key] = value
        # ★ 用户**显式**改过这两个开关 → 记下迁移标记，别再被一次性迁移改回来 ✓
        if key in ('strategy_next_on_new_bar', 'strategy_run_next'):
            values[STRATEGY_SWITCH_MARK] = True
        if key == 'indicator_refresh_interval_ms':
            for old in ('indicator_main_interval_ms',
                        'indicator_sub_interval_ms',
                        'indicator_custom_interval_ms'):
                values.pop(old, None)
        data['settings'] = values
        save(data)
    return values


#: 导出历史最多留 20 条 ✓
EXPORT_LIMIT = 20


def exports() -> list[dict[str, Any]]:
    """最近的导出记录（新的在前 ✓）"""
    return list(load().get('exports') or [])


def record_export(path: str, name: str = '', rows: int = 0) -> list[dict[str, Any]]:
    """记一条导出（同一个路径只留最新的那条 ✓）"""
    import time

    path = str(path or '').strip()
    if not path:
        return exports()
    entry = {'path': path, 'name': str(name or os.path.basename(path)),
             'rows': int(rows or 0), 'at': time.strftime('%Y-%m-%d %H:%M:%S')}
    with _LOCK:
        data = load()
        items = [item for item in (data.get('exports') or [])
                 if item.get('path') != path]
        items.insert(0, entry)
        data['exports'] = items[:EXPORT_LIMIT]
        save(data)
    return exports()


def remove_export(path: str) -> list[dict[str, Any]]:
    """删掉一条导出记录（只删记录，**文件还在** ✓）"""
    path = str(path or '').strip()
    if not path:
        return exports()
    with _LOCK:
        data = load()
        data['exports'] = [item for item in (data.get('exports') or [])
                           if item.get('path') != path]
        save(data)
    return exports()


def clear_exports() -> list[dict[str, Any]]:
    """清空导出历史（文件不动 ✓）"""
    with _LOCK:
        data = load()
        data['exports'] = []
        save(data)
    return []
