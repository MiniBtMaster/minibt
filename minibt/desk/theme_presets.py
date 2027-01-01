# -*- coding: utf-8 -*-
"""主题覆盖 + 「我的主题」命名预设（用户 2026-12-26）✓

外观 = 内置主题（5 套预设）+ 三个旋钮（底色 / 强调色 / 对比度）——
这里管两件事：

* **校验 / 归一化**那三个旋钮的值（`clean_override`）；
* **命名预设**：把当前生效的配色存成一个名字（`theme_presets` 设置项），
  以后一键切回来（`save` / `remove` / `find` / `load`）✓

存储：`user_prefs` 的 `theme_presets`（列表，最多 20 条，同名覆盖）：
``[{'name': '暗夜蓝', 'theme': 'graphite', 'background': '#0F1420',
    'accent': '#4C8DFF', 'contrast': 60}, …]``

不联网、不改界面 —— 纯数据 + 校验，方便单测 ✓
"""
from __future__ import annotations

import os
import re
from typing import Any

#: 设置项 key（`user_prefs` 白名单里要登记 ✓）
SETTING_KEY = 'theme_presets'

#: 导入 / 导出的 JSON 文件（`MINIBT_DESK_THEME_PRESETS_FILE` 可覆盖，测试用）✓
def export_file() -> str:
    env = str(os.environ.get('MINIBT_DESK_THEME_PRESETS_FILE') or '').strip()
    if env:
        return os.path.abspath(env)
    return os.path.join(os.path.expanduser('~'), '.minibt', 'ai',
                        'theme_presets.json')

#: 名字最长多少字 / 最多存几条
NAME_MAX = 24
MAX_PRESETS = 20

#: 内置预设 id（跟 `app.THEME_SETTINGS` 对齐；`system` 只在运行期解析，不写进预设）
THEME_IDS = ('graphite', 'dark', 'light', 'nord', 'solarized-light')

_HEX6 = re.compile(r'^#[0-9a-fA-F]{6}$')
_HEX3 = re.compile(r'^#[0-9a-fA-F]{3}$')


def normalize_hex(value: Any) -> str:
    """`#abc` / `#AABBCC` → `#AABBCC`；空 / 非法 → `''`（= 不覆盖）✓"""
    text = str(value or '').strip()
    if not text:
        return ''
    if _HEX6.match(text):
        return text.upper()
    if _HEX3.match(text):
        return ('#' + ''.join(ch * 2 for ch in text[1:])).upper()
    return ''


def normalize_contrast(value: Any, default: int = 50) -> int:
    """对比度 0..100（非法 → 默认 50）✓"""
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return int(default)
    return max(0, min(100, number))


def clean_name(value: Any) -> str:
    """预设名字：压掉空白 + 截到 24 字（空 → `''`）✓"""
    text = ' '.join(str(value or '').split())
    return text[:NAME_MAX]


def clean_override(raw: Any) -> dict[str, Any]:
    """各旋钮 + 主题 id 的归一化（脏数据一律降级成「不覆盖」）✓"""
    data = raw if isinstance(raw, dict) else {}
    theme = str(data.get('theme') or '').strip()
    out = {
        'theme': theme if (theme in THEME_IDS or theme == 'custom') else '',
        'background': normalize_hex(data.get('background')),
        'accent': normalize_hex(data.get('accent')),
        'contrast': normalize_contrast(data.get('contrast'), 50),
    }
    # 自定义主题的「强调色」字段（旧预设没带 → 不额外输出，保持旧结构兼容）
    if 'surface_accent' in data or 'surface_accent_opacity' in data:
        out['surface_accent'] = normalize_hex(data.get('surface_accent'))
        out['surface_accent_opacity'] = normalize_contrast(
            data.get('surface_accent_opacity'), 100)
    return out


def _rows() -> list[dict[str, Any]]:
    """读设置里的预设列表（顺带清洗脏数据）✓"""
    try:
        from . import user_prefs as _prefs
        raw = (_prefs.settings() or {}).get(SETTING_KEY)
    except Exception:                                            # noqa: BLE001
        return []
    items = raw if isinstance(raw, list) else []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        name = clean_name(item.get('name'))
        if not name or name in seen:
            continue
        seen.add(name)
        entry = clean_override(item)
        entry['name'] = name
        out.append(entry)
    return out[:MAX_PRESETS]


def load() -> list[dict[str, Any]]:
    """已保存的主题预设（按保存顺序）✓"""
    return _rows()


def find(name: Any) -> dict[str, Any] | None:
    wanted = clean_name(name)
    if not wanted:
        return None
    for item in _rows():
        if item['name'] == wanted:
            return dict(item)
    return None


def save(name: Any, current: Any) -> dict[str, Any] | None:
    """把当前配色存成命名预设（同名覆盖；超过 20 条丢最旧的）✓"""
    key = clean_name(name)
    if not key:
        return None
    entry = clean_override(current)
    entry['name'] = key
    rows = [item for item in _rows() if item['name'] != key]
    rows.append(entry)
    rows = rows[-MAX_PRESETS:]
    try:
        from . import user_prefs as _prefs
        _prefs.set_setting(SETTING_KEY, rows)
    except Exception:                                            # noqa: BLE001
        return None
    return entry


def remove(name: Any) -> bool:
    """删掉一个命名预设（返回有没有删到）✓"""
    key = clean_name(name)
    if not key:
        return False
    rows = _rows()
    kept = [item for item in rows if item['name'] != key]
    if len(kept) == len(rows):
        return False
    try:
        from . import user_prefs as _prefs
        _prefs.set_setting(SETTING_KEY, kept)
    except Exception:                                            # noqa: BLE001
        return False
    return True


def rename(old: Any, new: Any) -> dict[str, Any] | None:
    """改名字（新名字已存在且不是它自己 → 不覆盖，返回 None ✓）"""
    key = clean_name(old)
    target = clean_name(new)
    if not key or not target or key == target:
        return None
    rows = _rows()
    current = next((item for item in rows if item['name'] == key), None)
    if current is None:
        return None
    if any(item['name'] == target for item in rows):
        return None
    renamed = dict(current)
    renamed['name'] = target
    rows = [renamed if item['name'] == key else item for item in rows]
    try:
        from . import user_prefs as _prefs
        _prefs.set_setting(SETTING_KEY, rows)
    except Exception:                                            # noqa: BLE001
        return None
    return renamed


def export_all(path: str = '') -> dict[str, Any]:
    """把「我的主题」整份导出成 JSON（默认 `~/.minibt/ai/theme_presets.json`）✓"""
    import json
    rows = _rows()
    target = os.path.abspath(str(path or '').strip() or export_file())
    payload = {'version': 1, 'kind': 'minibt-desk-theme-presets',
               'presets': rows}
    try:
        folder = os.path.dirname(target)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(target, 'w', encoding='utf-8') as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=1)
    except OSError as error:
        return {'ok': False, 'error': f'写文件失败：{error!r}'}
    return {'ok': True, 'path': target, 'count': len(rows), 'presets': rows}


def import_entries(raw: Any, *, replace: bool = False) -> dict[str, Any]:
    """导入预设（JSON 文本 / 列表 / dict 都认；同名覆盖，默认合并）✓

    返回 ``{'ok', 'added', 'updated', 'total', 'presets'}``。
    """
    import json
    data = raw
    if isinstance(raw, (str, bytes)):
        try:
            data = json.loads(raw)
        except (ValueError, TypeError) as error:
            return {'ok': False, 'error': f'JSON 解析失败：{error!r}'}
    items = data
    if isinstance(data, dict):
        items = data.get('presets') if 'presets' in data else [data]
    if not isinstance(items, list):
        return {'ok': False, 'error': '格式不对：需要 presets 列表'}
    incoming: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = clean_name(item.get('name'))
        if not name:
            continue
        entry = clean_override(item)
        entry['name'] = name
        incoming.append(entry)
    if not incoming:
        return {'ok': False, 'error': '没有可导入的预设（要 name 字段）'}
    current = [] if replace else _rows()
    by_name = {item['name']: item for item in current}
    added = updated = 0
    for entry in incoming:
        if entry['name'] in by_name:
            updated += 1
        else:
            added += 1
        by_name[entry['name']] = entry
    rows = list(by_name.values())[-MAX_PRESETS:]
    try:
        from . import user_prefs as _prefs
        _prefs.set_setting(SETTING_KEY, rows)
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'写入失败：{error!r}'}
    return {'ok': True, 'added': added, 'updated': updated,
            'total': len(rows), 'presets': rows}


def import_file(path: str = '', *, replace: bool = False) -> dict[str, Any]:
    """从 JSON 文件导入（默认同一个导出路径 ✓）"""
    target = os.path.abspath(str(path or '').strip() or export_file())
    try:
        with open(target, encoding='utf-8') as handle:
            raw = handle.read()
    except OSError as error:
        return {'ok': False, 'error': f'读文件失败：{error!r}（{target}）'}
    result = import_entries(raw, replace=replace)
    result['path'] = target
    return result


__all__ = [
    'SETTING_KEY', 'NAME_MAX', 'MAX_PRESETS', 'THEME_IDS', 'export_file',
    'normalize_hex', 'normalize_contrast', 'clean_name', 'clean_override',
    'load', 'find', 'save', 'remove', 'rename',
    'export_all', 'import_entries', 'import_file',
]
