"""品种主数据（instrument master）/ 身份连续性（B3）。

把同一个标的的多种写法收敛到一个稳定 id：本地 CSV 名（可多个周期）、
交易所 + 代码、真实合约代码、别名、历史代码段（改名 / 换代码）都挂在一条
记录上。改名用 ``renamed_to`` 形成链，旧代码 / 旧别名 / 旧本地名仍能解析
到当前记录；复权因子元数据随记录保存，读取复权结果可审计。

存储 JSON（默认与 `user_prefs.PREFS_FILE` 同目录的
``desk_instruments.json``；可用 ``MINIBT_DESK_INSTRUMENTS`` 覆盖）::

    {
      "version": 1,
      "instruments": {
        "DCE.l2609": {
          "id": "DCE.l2609",
          "name": "塑料2609",
          "market": "futures",
          "exchange": "DCE",
          "code": "l2609",
          "real_symbol": "DCE.l2609",
          "aliases": ["l2609"],
          "local_names": ["l2609_60", "l2609_300"],
          "contracts": [],
          "status": "active",
          "renamed_to": "",
          "valid_from": "",
          "valid_to": "",
          "adjust": {},
          "note": "",
          "updated_at": "2026-12-22T00:00:00+08:00"
        }
      }
    }

本模块**不联网**，只读写这一个小 JSON。
"""
from __future__ import annotations

import copy
import json
import os
import re
import threading
from datetime import datetime, timezone
from typing import Any, Iterable

from . import symbols as _symbols

#: 品种状态：活跃 / 已退市 / 已改名（旧记录指向新记录）
INSTRUMENT_STATUSES = ('active', 'delisted', 'renamed')
_STATUS_ALIASES = {
    '活跃': 'active', '正常': 'active', 'active': 'active',
    '退市': 'delisted', '已退市': 'delisted', 'delisted': 'delisted',
    '改名': 'renamed', '已改名': 'renamed', 'renamed': 'renamed',
}
_LOCK = threading.RLock()


class InstrumentError(ValueError):
    """主数据操作失败（参数不合法 / 目标不存在 / 改名成环）"""


class InstrumentConflictError(InstrumentError):
    """同一 token（id / 合约 / 别名 / 本地名）被多个品种占用"""

    def __init__(self, message: str,
                 conflicts: list[dict[str, Any]] | None = None):
        super().__init__(message)
        self.conflicts = list(conflicts or [])


def default_instruments_path() -> str:
    """默认主数据文件（测试 / 多实例可用环境变量隔离 ✓）"""
    env = os.environ.get('MINIBT_DESK_INSTRUMENTS', '').strip()
    if env:
        return os.path.abspath(os.path.expanduser(env))
    try:
        from . import user_prefs as _prefs
        prefs = str(getattr(_prefs, 'PREFS_FILE', '') or '')
        if prefs:
            folder = os.path.dirname(os.path.abspath(os.path.expanduser(prefs)))
            if folder:
                return os.path.join(folder, 'desk_instruments.json')
    except Exception:                                            # noqa: BLE001
        ...
    return os.path.join(os.path.expanduser('~'), '.minibt',
                        'desk_instruments.json')


def _text(value: Any) -> str:
    return str(value if value is not None else '').strip()


def _token(value: Any) -> str:
    return _text(value).lower()


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds')


def _list_of(value: Any) -> list[str]:
    """字符串 / 列表 → 去空去重的字符串列表（保留原大小写 / 顺序）"""
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        raw = list(value)
    else:
        raw = re.split(r'[\n,，;；]+', str(value))
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        text = _text(item)
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
    return out


def normalize_status(value: Any) -> str:
    text = _token(value)
    if not text:
        return 'active'
    text = _STATUS_ALIASES.get(text, text)
    return text if text in INSTRUMENT_STATUSES else 'active'


def _record_tokens(record: dict[str, Any]) -> list[tuple[str, str]]:
    """记录拥有的全部唯一 token（id / 真实合约 / 别名 / 本地名 / 历史代码）"""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(kind: str, value: Any) -> None:
        text = _text(value)
        if not text:
            return
        token = text.lower()
        if token in seen:
            return
        seen.add(token)
        out.append((kind, text))

    add('id', record.get('id'))
    add('real_symbol', record.get('real_symbol'))
    for item in record.get('aliases') or []:
        add('aliases', item)
    for item in record.get('local_names') or []:
        add('local_names', item)
    for item in record.get('contracts') or []:
        add('contracts', item)
    return out


def _merge_record(data: dict[str, Any],
                  existing: dict[str, Any] | None = None) -> dict[str, Any]:
    """合并 / 规范化一条记录（不检查冲突，不落盘）"""
    base = dict(existing or {})
    data = dict(data or {})

    id_text = _text(data.get('id') or data.get('instrument_id'))
    if not id_text:
        id_text = _text(base.get('id'))
    real_symbol = (_text(data.get('real_symbol'))
                   if 'real_symbol' in data
                   else _text(base.get('real_symbol')))
    if not real_symbol and 'symbol' in data:
        real_symbol = _text(data.get('symbol'))
    exchange = (_text(data.get('exchange')) if 'exchange' in data
                else _text(base.get('exchange')))
    code = _text(data.get('code')) if 'code' in data else _text(base.get('code'))
    if real_symbol and (not exchange or not code):
        ex2, code2 = _symbols.split_symbol(real_symbol)
        exchange = exchange or ex2
        code = code or code2
    if not id_text and exchange and code:
        id_text = f'{exchange.upper()}.{code}'
    if not id_text and real_symbol:
        id_text = real_symbol

    aliases = (_list_of(data.get('aliases')) if 'aliases' in data
               else _list_of(base.get('aliases')))
    local_names = (_list_of(data.get('local_names'))
                   if 'local_names' in data
                   else _list_of(base.get('local_names')))
    contracts = (_list_of(data.get('contracts')) if 'contracts' in data
                 else _list_of(base.get('contracts')))
    if not id_text and aliases:
        id_text = aliases[0]
    if not id_text and local_names:
        id_text = local_names[0]
    if not id_text:
        raise InstrumentError('需要 id / real_symbol / alias / local_name 之一')

    if not real_symbol and exchange and code:
        real_symbol = f'{exchange.upper()}.{code}'
    if not exchange or not code:
        ex2, code2 = _symbols.split_symbol(real_symbol)
        exchange = exchange or ex2
        code = code or code2

    name = (_text(data.get('name')) if 'name' in data
            else _text(base.get('name')))
    market = (_text(data.get('market')) if 'market' in data
              else _text(base.get('market')))
    if not market and real_symbol:
        market = _symbols.owner_of(real_symbol)

    renamed_to = (_text(data.get('renamed_to')) if 'renamed_to' in data
                  else _text(base.get('renamed_to')))
    if renamed_to and _token(renamed_to) == _token(id_text):
        raise InstrumentError(f'renamed_to 不能指向自身：{id_text}')
    raw_status = data.get('status') if 'status' in data else base.get('status')
    if _text(raw_status):
        status = normalize_status(raw_status)
    elif renamed_to:
        status = 'renamed'
    else:
        status = normalize_status(base.get('status') or 'active')

    if 'adjust' in data:
        raw_adjust = data.get('adjust')
        if isinstance(raw_adjust, dict):
            adjust = {} if not raw_adjust else {
                **dict(base.get('adjust') or {}),
                **{str(key): value for key, value in raw_adjust.items()
                   if value not in (None, '')},
            }
        elif raw_adjust in (None, ''):
            adjust = {}
        else:
            adjust = {'note': str(raw_adjust)}
    else:
        adjust = dict(base.get('adjust') or {})

    def scalar(key: str) -> str:
        if key in data:
            return _text(data.get(key))
        return _text(base.get(key))

    return {
        'id': id_text,
        'name': name,
        'market': market,
        'exchange': exchange.upper() if exchange else '',
        'code': code,
        'real_symbol': real_symbol,
        'aliases': aliases,
        'local_names': local_names,
        'contracts': contracts,
        'status': status,
        'renamed_to': renamed_to,
        'valid_from': scalar('valid_from'),
        'valid_to': scalar('valid_to'),
        'adjust': adjust,
        'note': scalar('note'),
        'updated_at': _now(),
    }


def _raw_lookup(records: dict[str, dict[str, Any]],
                query: Any) -> dict[str, Any]:
    """在原始记录里查 token（不跟随改名）；返回 matched id / 字段 / 歧义"""
    text = _text(query)
    token = text.lower()
    if not token:
        return {'ok': False, 'reason': 'empty'}
    # 先精确匹配 key / id（忽略大小写）
    for key, record in records.items():
        if _token(key) == token or _token(record.get('id')) == token:
            return {'ok': True, 'id': key, 'matched_by': 'id'}
    hits: dict[str, str] = {}
    for key, record in records.items():
        for kind, value in _record_tokens(record):
            if value.lower() == token:
                hits.setdefault(key, kind)
    if not hits:
        # 最后再按显示名精确匹配（仅当唯一）
        for key, record in records.items():
            if _token(record.get('name')) == token:
                hits.setdefault(key, 'name')
    if len(hits) == 1:
        key, kind = next(iter(hits.items()))
        return {'ok': True, 'id': key, 'matched_by': kind}
    if len(hits) > 1:
        return {'ok': False, 'reason': 'ambiguous',
                'candidates': sorted(hits)}
    return {'ok': False, 'reason': 'not_found'}


def _rename_cycle(records: dict[str, dict[str, Any]], start_id: str) -> bool:
    """跟随 renamed_to 是否回到已经过的记录（环）"""
    seen: set[str] = set()
    current = str(start_id or '')
    while current:
        token = current.lower()
        if token in seen:
            return True
        seen.add(token)
        record = records.get(current)
        if not isinstance(record, dict):
            return False
        target = _text(record.get('renamed_to'))
        if not target:
            return False
        match = _raw_lookup(records, target)
        if not match.get('ok'):
            return False
        next_id = str(match.get('id') or '')
        if not next_id:
            return False
        if next_id.lower() in seen:
            return True
        current = next_id
    return False


class InstrumentRegistry:
    """品种主数据注册表（JSON 持久化；线程安全）"""

    def __init__(self, path: str = ''):
        self.path = str(path or default_instruments_path())
        self._lock = _LOCK
        self._data: dict[str, Any] | None = None
        self._sig: tuple[int, int] | None = None
        self._exists = False

    # ------------------------------------------------------------ 读写
    def _empty(self) -> dict[str, Any]:
        return {'version': 1, 'instruments': {}}

    def _file_sig(self) -> tuple[int, int] | None:
        try:
            stat = os.stat(self.path)
            return int(stat.st_mtime_ns), int(stat.st_size)
        except OSError:
            return None

    def _load(self) -> dict[str, Any]:
        sig = self._file_sig()
        if self._data is not None and self._sig == sig:
            return self._data
        if sig is None:
            data = self._empty()
            self._exists = False
        else:
            try:
                with open(self.path, encoding='utf-8') as handle:
                    raw = json.load(handle)
                data = raw if isinstance(raw, dict) else self._empty()
                if not isinstance(data.get('instruments'), dict):
                    data['instruments'] = {}
                data['version'] = int(data.get('version') or 1)
                self._exists = True
            except (OSError, ValueError):
                data = self._empty()
                self._exists = False
        self._data = data
        self._sig = sig
        return data

    def _save(self, data: dict[str, Any]) -> None:
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        temp = self.path + '.tmp'
        with open(temp, 'w', encoding='utf-8') as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(temp, self.path)
        self._data = data
        self._sig = self._file_sig()
        self._exists = True

    def exists(self) -> bool:
        with self._lock:
            return bool(self._file_sig() is not None or self._exists)

    # ------------------------------------------------------------ 查询
    def records(self) -> list[dict[str, Any]]:
        with self._lock:
            records = self._load().get('instruments') or {}
            return [copy.deepcopy(records[key])
                    for key in sorted(records, key=lambda item: item.lower())]

    def get(self, instrument_id: str) -> dict[str, Any] | None:
        """按 id / 真实合约 / 别名 / 本地名取当前记录（跟随改名）"""
        res = self.resolve(instrument_id)
        if res.get('ok') and isinstance(res.get('record'), dict):
            return copy.deepcopy(res['record'])
        return None

    def resolve(self, query: Any) -> dict[str, Any]:
        """解析任意写法 → 当前品种（跟随 renamed_to 链）✓"""
        text = _text(query)
        if not text:
            return {'ok': False, 'query': text, 'reason': 'empty'}
        with self._lock:
            records = self._load().get('instruments') or {}
            match = _raw_lookup(records, text)
            if not match.get('ok'):
                return {'ok': False, 'query': text,
                        'reason': str(match.get('reason') or 'not_found'),
                        **({k: match[k] for k in ('candidates',)
                            if k in match})}
            matched_id = str(match.get('id') or '')
            matched_by = str(match.get('matched_by') or '')
            chain: list[str] = []
            seen: set[str] = set()
            current = matched_id
            broken = False
            while current:
                token = current.lower()
                if token in seen:
                    break
                seen.add(token)
                chain.append(current)
                record = records.get(current)
                if not isinstance(record, dict):
                    broken = True
                    break
                target = _text(record.get('renamed_to'))
                if not target:
                    break
                next_match = _raw_lookup(records, target)
                if not next_match.get('ok'):
                    broken = True
                    break
                current = str(next_match.get('id') or '')
            record = records.get(current)
            if not isinstance(record, dict):
                return {'ok': False, 'query': text, 'reason': 'not_found'}
            return {
                'ok': True,
                'query': text,
                'id': current,
                'record': copy.deepcopy(record),
                'matched_id': matched_id,
                'matched_by': matched_by,
                'chain': chain,
                'renamed': current.lower() != matched_id.lower(),
                'broken': broken,
            }

    def _related_ids(self, result: dict[str, Any],
                     records: dict[str, dict[str, Any]]) -> list[str]:
        """当前品种 + 所有改名到它的历史记录（含链）✓"""
        current_id = str(result.get('id') or '')
        ids: list[str] = []
        for key in records:
            key_res = self.resolve(key)
            if (key_res.get('ok')
                    and _token(key_res.get('id')) == _token(current_id)):
                ids.append(key)
        for iid in result.get('chain') or []:
            if iid not in ids:
                ids.append(iid)
        return ids

    def local_names_for(self, query: Any) -> list[str]:
        """任意写法 → 关联的全部本地 CSV 名（含改名链上的旧名）✓"""
        res = self.resolve(query)
        if not res.get('ok'):
            return []
        with self._lock:
            records = self._load().get('instruments') or {}
            out: list[str] = []
            seen: set[str] = set()
            for iid in self._related_ids(res, records):
                record = records.get(iid) or {}
                for name in record.get('local_names') or []:
                    text = _text(name)
                    token = text.lower()
                    if text and token not in seen:
                        seen.add(token)
                        out.append(text)
            return out

    def aliases_for(self, query: Any) -> list[str]:
        """任意写法 → 关联的全部别名（含改名链上的旧别名）✓"""
        res = self.resolve(query)
        if not res.get('ok'):
            return []
        with self._lock:
            records = self._load().get('instruments') or {}
            out: list[str] = []
            seen: set[str] = set()
            for iid in self._related_ids(res, records):
                record = records.get(iid) or {}
                for alias in record.get('aliases') or []:
                    text = _text(alias)
                    token = text.lower()
                    if text and token not in seen:
                        seen.add(token)
                        out.append(text)
            return out

    def search(self, text: str = '', limit: int = 50) -> list[dict[str, Any]]:
        """模糊搜索品种（id / 名称 / 交易所代码 / 别名 / 本地名 / 历史代码）"""
        query = _token(text)
        with self._lock:
            records = self._load().get('instruments') or {}
            if not query:
                return [{'record': copy.deepcopy(record), 'matched_by': 'all',
                         'score': 0, 'current_id':
                             (self.resolve(key) or {}).get('id') or key}
                        for key, record in sorted(records.items(),
                                                  key=lambda item:
                                                  item[0].lower())]
            out: list[dict[str, Any]] = []
            for key, record in records.items():
                fields: list[tuple[str, Any]] = [
                    ('id', record.get('id')),
                    ('real_symbol', record.get('real_symbol')),
                    ('exchange', record.get('exchange')),
                    ('code', record.get('code')),
                    ('name', record.get('name')),
                    ('aliases', record.get('aliases')),
                    ('local_names', record.get('local_names')),
                    ('contracts', record.get('contracts')),
                ]
                best = 0
                matched_by = ''
                for kind, value in fields:
                    values = value if isinstance(value, (list, tuple)) else [value]
                    for item in values:
                        candidate = _token(item)
                        if not candidate:
                            continue
                        if candidate == query and best < 100:
                            best, matched_by = 100, kind
                        elif candidate.startswith(query) and best < 80:
                            best, matched_by = 80, kind
                        elif query in candidate and best < 50:
                            best, matched_by = 50, kind
                if best:
                    resolved = self.resolve(key)
                    out.append({
                        'record': copy.deepcopy(record),
                        'matched_by': matched_by,
                        'score': best,
                        'current_id': (resolved.get('id')
                                       if resolved.get('ok') else key),
                    })
            out.sort(key=lambda row: (-row['score'],
                                      _token(row['record'].get('id'))))
            return out[:max(1, int(limit or 50))]

    # ------------------------------------------------------------ 写入
    def upsert(self, data: dict[str, Any] | None = None,
               **kwargs: Any) -> dict[str, Any]:
        """新增 / 更新品种（id 可留空自动生成；冲突直接拒绝）✓"""
        payload = dict(data or {})
        payload.update({key: value for key, value in kwargs.items()
                        if value is not None})
        with self._lock:
            store = self._load()
            records = store.get('instruments') or {}
            temporary = _merge_record(payload, None)
            explicit_id = _text(payload.get('id')
                                or payload.get('instrument_id'))
            existing_id = ''
            if explicit_id:
                token = explicit_id.lower()
                for key in records:
                    if key.lower() == token or _token(
                            (records.get(key) or {}).get('id')) == token:
                        existing_id = key
                        break
            else:
                owners: set[str] = set()
                for _kind, value in _record_tokens(temporary):
                    match = _raw_lookup(records, value)
                    if match.get('ok'):
                        owners.add(str(match.get('id') or ''))
                    elif match.get('reason') == 'ambiguous':
                        raise InstrumentConflictError(
                            f'token 有歧义：{value}',
                            [{'token': value, 'kind': 'ambiguous',
                              'existing': match.get('candidates') or []}])
                if len(owners) == 1:
                    existing_id = next(iter(owners))
                elif len(owners) > 1:
                    raise InstrumentConflictError(
                        '记录命中多个已有品种',
                        [{'token': value, 'kind': 'ambiguous',
                          'existing': sorted(owners)}
                         for _kind, value in _record_tokens(temporary)])
            existing = records.get(existing_id) if existing_id else None
            if existing is not None:
                temporary = _merge_record(payload, existing)
                temporary['id'] = existing_id
            conflicts = self._conflicts(records, temporary,
                                        exclude_id=existing_id)
            if conflicts:
                detail = '; '.join(
                    f"{row['kind']}:{row['token']} → "
                    f"{','.join(item['id'] for item in row['existing'])}"
                    for row in conflicts)
                raise InstrumentConflictError(
                    f'品种映射冲突：{detail}', conflicts)
            preview = dict(records)
            preview[temporary['id']] = temporary
            if _rename_cycle(preview, temporary['id']):
                raise InstrumentError(
                    f"改名链形成环：{temporary['id']} → "
                    f"{temporary.get('renamed_to')}")
            new_records = dict(records)
            new_records[temporary['id']] = temporary
            store['instruments'] = new_records
            self._save(store)
            return copy.deepcopy(temporary)

    def _conflicts(self, records: dict[str, dict[str, Any]],
                   record: dict[str, Any],
                   *, exclude_id: str = '') -> list[dict[str, Any]]:
        exclude = _token(exclude_id)
        owners: dict[str, list[dict[str, str]]] = {}
        for key, other in records.items():
            if _token(key) == exclude:
                continue
            for kind, value in _record_tokens(other):
                owners.setdefault(value.lower(), []).append(
                    {'id': key, 'kind': kind})
        out: list[dict[str, Any]] = []
        for kind, value in _record_tokens(record):
            hit = owners.get(value.lower())
            if hit:
                out.append({'token': value, 'kind': kind,
                            'existing': list(hit)})
        return out

    def remove(self, query: str) -> dict[str, Any]:
        """删除一条品种记录（顺带清掉指向它的改名引用）"""
        res = self.resolve(query)
        if not res.get('ok'):
            raise InstrumentError(f'找不到品种：{query}')
        target_id = str(res['id'])
        with self._lock:
            store = self._load()
            records = store.get('instruments') or {}
            removed = records.pop(target_id, None)
            if removed is None:
                raise InstrumentError(f'找不到品种：{query}')
            for other in records.values():
                if _token(other.get('renamed_to')) == _token(target_id):
                    other['renamed_to'] = ''
                    if other.get('status') == 'renamed':
                        other['status'] = 'active'
                    other['updated_at'] = _now()
            store['instruments'] = records
            self._save(store)
            return copy.deepcopy(removed)

    def link_local(self, local_name: str, target: str, *,
                   replace: bool = False) -> dict[str, Any]:
        """把本地 CSV 名绑定到某品种（一个 CSV 只能绑定到一个品种）✓"""
        local = _text(local_name)
        if not local:
            raise InstrumentError('local_name 不能为空')
        res = self.resolve(target)
        if not res.get('ok'):
            raise InstrumentError(f'找不到品种：{target}')
        target_id = str(res['id'])
        token = local.lower()
        with self._lock:
            store = self._load()
            records = store.get('instruments') or {}
            target_record = records.get(target_id)
            if not isinstance(target_record, dict):
                raise InstrumentError(f'找不到品种：{target}')
            owner_id = ''
            for key, record in records.items():
                if token in {_token(item)
                             for item in record.get('local_names') or []}:
                    owner_id = key
                    break
            if owner_id and _token(owner_id) != _token(target_id):
                owner_res = self.resolve(owner_id)
                same_chain = (owner_res.get('ok')
                              and _token(owner_res.get('id')) == _token(target_id))
                if not same_chain:
                    if not replace:
                        raise InstrumentConflictError(
                            f'本地数据 {local} 已绑定到 {owner_id}',
                            [{'token': local, 'kind': 'local_names',
                              'existing': [{'id': owner_id,
                                            'kind': 'local_names'}]}])
                    owner = records.get(owner_id) or {}
                    owner['local_names'] = [
                        item for item in owner.get('local_names') or []
                        if _token(item) != token]
                    owner['updated_at'] = _now()
                else:
                    # 同一条改名链上已有 → 保持唯一，不重复挂到新旧两条记录 ✓
                    return copy.deepcopy(target_record)
            names = _list_of(target_record.get('local_names'))
            if token not in {_token(item) for item in names}:
                names.append(local)
                target_record['local_names'] = names
                target_record['updated_at'] = _now()
                store['instruments'] = records
                self._save(store)
            return copy.deepcopy(target_record)

    def unlink_local(self, local_name: str, target: str = '') -> dict[str, Any]:
        """解除本地 CSV 名绑定（可限定品种）✓"""
        local = _text(local_name)
        if not local:
            raise InstrumentError('local_name 不能为空')
        token = local.lower()
        allowed: set[str] | None = None
        if _text(target):
            res = self.resolve(target)
            if not res.get('ok'):
                raise InstrumentError(f'找不到品种：{target}')
            allowed = {str(iid).lower() for iid in res.get('chain') or []}
        with self._lock:
            store = self._load()
            records = store.get('instruments') or {}
            removed_from: list[str] = []
            for key, record in records.items():
                if allowed is not None and key.lower() not in allowed:
                    continue
                names = record.get('local_names') or []
                kept = [item for item in names if _token(item) != token]
                if len(kept) != len(names):
                    record['local_names'] = kept
                    record['updated_at'] = _now()
                    removed_from.append(key)
            if removed_from:
                store['instruments'] = records
                self._save(store)
            return {'ok': bool(removed_from), 'local_name': local,
                    'removed_from': sorted(removed_from)}

    def bind_local(self, local_name: str, *, instrument_id: str = '',
                   symbol: str = '', name: str = '',
                   exchange: str = '', code: str = '',
                   aliases: Any = None,
                   replace: bool = False) -> dict[str, Any]:
        """本地 CSV → 品种：能解析到已有品种就绑定，否则按信息自动建一条 ✓"""
        local = _text(local_name)
        if not local:
            raise InstrumentError('local_name 不能为空')
        for candidate in (instrument_id, symbol):
            if not _text(candidate):
                continue
            res = self.resolve(candidate)
            if res.get('ok'):
                return self.link_local(local, str(res['id']),
                                       replace=replace)
        payload: dict[str, Any] = {'local_names': [local]}
        if _text(instrument_id):
            payload['id'] = _text(instrument_id)
        if _text(symbol):
            payload['real_symbol'] = _text(symbol)
            if not exchange or not code:
                ex2, code2 = _symbols.split_symbol(_text(symbol))
                exchange = exchange or ex2
                code = code or code2
        if _text(name):
            payload['name'] = _text(name)
        if _text(exchange):
            payload['exchange'] = _text(exchange)
        if _text(code):
            payload['code'] = _text(code)
        if aliases is not None:
            payload['aliases'] = aliases
        if not payload.get('name'):
            payload['name'] = local
        record = self.upsert(payload)
        # 若同名本地 CSV 原本绑在别的品种：upsert 会冲突，这里不静默覆盖 ✓
        return record

    def rename(self, old: str, new: str, *,
               effective_date: str = '') -> dict[str, Any]:
        """改名连续性：旧记录 status=renamed + renamed_to 指向新记录 ✓"""
        old_text = _text(old)
        new_text = _text(new)
        if not old_text or not new_text:
            raise InstrumentError('rename 需要 old 与 new')
        with self._lock:
            store = self._load()
            records = store.get('instruments') or {}
            old_match = _raw_lookup(records, old_text)
            if not old_match.get('ok'):
                raise InstrumentError(f'找不到旧品种：{old}')
            old_id = str(old_match.get('id') or '')
            new_res = self.resolve(new_text)
            if not new_res.get('ok'):
                raise InstrumentError(f'找不到新品种：{new}')
            new_id = str(new_res.get('id') or '')
            if old_id.lower() == new_id.lower():
                raise InstrumentError('不能改名到自身')
            old_record = records.get(old_id)
            if not isinstance(old_record, dict):
                raise InstrumentError(f'找不到旧品种：{old}')
            preview = copy.deepcopy(records)
            old_copy = preview.get(old_id) or old_record
            old_copy['status'] = 'renamed'
            old_copy['renamed_to'] = new_id
            if _text(effective_date):
                old_copy['valid_to'] = _text(effective_date)
            old_copy['updated_at'] = _now()
            preview[old_id] = old_copy
            if _rename_cycle(preview, old_id):
                raise InstrumentError(
                    f'改名会形成环：{old_id} → {new_id}')
            records[old_id] = old_copy
            store['instruments'] = records
            self._save(store)
            return {
                'old': copy.deepcopy(old_copy),
                'new': copy.deepcopy(records.get(new_id)),
                'id': new_id,
                'effective_date': _text(effective_date),
            }

    def set_adjust_meta(self, query: str,
                        meta: dict[str, Any] | None = None) -> dict[str, Any]:
        """写入 / 更新复权因子元数据（仅元数据，不改行情价格）✓"""
        res = self.resolve(query)
        if not res.get('ok'):
            raise InstrumentError(f'找不到品种：{query}')
        target_id = str(res['id'])
        with self._lock:
            store = self._load()
            records = store.get('instruments') or {}
            record = records.get(target_id)
            if not isinstance(record, dict):
                raise InstrumentError(f'找不到品种：{query}')
            merged = dict(record.get('adjust') or {})
            merged.update({str(key): value
                           for key, value in (meta or {}).items()
                           if value not in (None, '')})
            record['adjust'] = merged
            record['updated_at'] = _now()
            records[target_id] = record
            store['instruments'] = records
            self._save(store)
            return copy.deepcopy(record)

    # ------------------------------------------------------------ 查重 / 审计
    def audit(self, local_names: Iterable[Any] | None = None) -> dict[str, Any]:
        """查重 + 断链 / 环 / 未绑定本地文件审计 ✓"""
        with self._lock:
            records = self._load().get('instruments') or {}
            token_owners: dict[str, set[str]] = {}
            token_display: dict[str, str] = {}
            token_kinds: dict[str, set[str]] = {}
            for key, record in records.items():
                for kind, value in _record_tokens(record):
                    token = value.lower()
                    token_owners.setdefault(token, set()).add(key)
                    token_display.setdefault(token, value)
                    token_kinds.setdefault(token, set()).add(kind)
            duplicates = []
            for token, ids in token_owners.items():
                if len(ids) < 2:
                    continue
                duplicates.append({
                    'token': token_display.get(token, token),
                    'kinds': sorted(token_kinds.get(token) or []),
                    'ids': sorted(ids),
                })
            duplicates.sort(key=lambda row: (row['token'].lower(),
                                             row['ids']))
            broken_renames = []
            rename_cycles = []
            for key, record in records.items():
                target = _text(record.get('renamed_to'))
                if not target:
                    continue
                if _rename_cycle(records, key):
                    rename_cycles.append({'id': key, 'renamed_to': target})
                    continue
                match = _raw_lookup(records, target)
                if not match.get('ok'):
                    broken_renames.append({
                        'id': key,
                        'renamed_to': target,
                        'reason': str(match.get('reason') or 'not_found'),
                    })
            orphan: list[str] = []
            missing: list[dict[str, str]] = []
            if local_names is not None:
                provided = _list_of(local_names)
                provided_map = {name.lower(): name for name in provided}
                linked: set[str] = set()
                for record in records.values():
                    for name in record.get('local_names') or []:
                        linked.add(_token(name))
                orphan = [name for name in provided
                          if name.lower() not in linked]
                for key, record in records.items():
                    for name in record.get('local_names') or []:
                        text = _text(name)
                        if text and text.lower() not in provided_map:
                            missing.append({'id': key, 'local_name': text})
            return {
                'ok': (not duplicates and not broken_renames
                       and not rename_cycles),
                'counts': {
                    'instruments': len(records),
                    'local_names': sum(len(record.get('local_names') or [])
                                       for record in records.values()),
                    'aliases': sum(len(record.get('aliases') or [])
                                   for record in records.values()),
                },
                'duplicates': duplicates,
                'broken_renames': broken_renames,
                'rename_cycles': rename_cycles,
                'orphan_local_names': orphan,
                'missing_local_names': missing,
            }

    def snapshot(self,
                 local_names: Iterable[Any] | None = None) -> dict[str, Any]:
        with self._lock:
            records = self._load().get('instruments') or {}
            instruments = [copy.deepcopy(records[key])
                           for key in sorted(records, key=lambda item:
                                             item.lower())]
        return {
            'version': 1,
            'path': self.path,
            'instruments': instruments,
            'count': len(instruments),
            'audit': self.audit(local_names=local_names),
        }
