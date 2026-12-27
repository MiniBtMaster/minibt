"""D6：声明式模块 SDK（个人包 manifest 之上的轻量 panel / command 扩展）✓

安装包只需在 ``manifest.json`` 增加一个 ``ui`` 段（不写任何可执行前端代码）：

```json
{
  "type": "module",
  "name": "demo-module",
  "version": "1.0.0",
  "ui": {
    "panels": [
      {"id": "overview", "label": "模块概览", "format": "markdown",
       "file": "overview.md"},
      {"id": "metrics", "label": "关键指标", "format": "kv",
       "items": [{"key": "版本", "value": "1.0"}]},
      {"id": "table", "label": "数据表", "format": "table",
       "columns": ["A", "B"], "rows": [[1, 2]]}
    ],
    "commands": [
      {"id": "open-overview", "label": "打开模块概览",
       "action": "open_panel", "panel": "overview"},
      {"id": "say-hi", "label": "模块提示", "action": "notify",
       "message": "Hello"},
      {"id": "list-packages", "label": "列出个人包", "action": "command",
       "command": "personal_package", "payload": {"action": "list"}}
    ]
  }
}
```

安全约束沿用 `packages.py`：
* 所有 id 只允许 ``[A-Za-z][A-Za-z0-9_-]{0,40}``；
* 面板正文只能是文本 / Markdown / kv / table（拒绝任意 HTML / JS 执行）；
* ``file`` 必须通过包内相对路径校验且存在于安装包；
* 面板 / 命令数量、正文长度、表格行列数全部有上限；
* 只有 **启用（enabled）** 的包才会把 panel / command 暴露给前端。
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

ID_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_-]{0,40}$')
COMMAND_RE = re.compile(r'^[a-z][a-z0-9_]{1,60}$')
FORMATS = ('text', 'markdown', 'kv', 'table', 'form')
ACTIONS = ('open_panel', 'notify', 'command')
PERMISSIONS = ('ui', 'notify', 'command', 'network', 'filesystem')
SIDE_EFFECTS = ('none', 'ui', 'notify', 'command', 'network',
                'filesystem', 'trade')
#: 模块 action=command 白名单：无需额外 permissions / 二次确认即可调用 ✓
SAFE_COMMANDS = frozenset({
    'personal_package', 'personal_menu', 'indicator_menu',
    'module_sdk', 'personal_add_dir', 'pick_personal',
})
MAX_PERMISSIONS = 20
LEVELS = ('info', 'success', 'warning', 'error')
FORM_TYPES = ('text', 'number', 'integer', 'select', 'checkbox', 'textarea',
              'password')
MAX_PANELS = 20
MAX_COMMANDS = 40
MAX_TEXT_CHARS = 20000
MAX_MESSAGE_CHARS = 500
MAX_KV_ITEMS = 100
MAX_TABLE_COLUMNS = 20
MAX_TABLE_ROWS = 1000
MAX_PAYLOAD_CHARS = 4000
MAX_PANEL_ACTIONS = 10
MAX_FIELDS = 20
MAX_SELECT_OPTIONS = 50
MAX_CONDITION_VALUES = 20
CONDITION_OPS = ('equals', 'not_equals', 'in')


def _short(value: Any, limit: int) -> str:
    return str(value if value is not None else '').strip()[:limit]


def _safe_rel(path: Any) -> str:
    text = str(path or '').replace('\\', '/').strip()
    if not text or text.startswith('/') or '\x00' in text:
        return ''
    if re.match(r'^[A-Za-z]:', text):
        return ''
    parts = [part for part in text.split('/') if part not in ('', '.')]
    if not parts or any(part == '..' for part in parts):
        return ''
    return '/'.join(parts)


def _read_panel_file(rel: str, files: dict[str, Any] | None,
                     folder: str = '') -> str | None:
    clean = _safe_rel(rel)
    if not clean:
        return None
    if files is not None:
        data = files.get(clean)
        if isinstance(data, bytes):
            try:
                return data.decode('utf-8')
            except UnicodeDecodeError:
                return None
        if isinstance(data, str):
            return data
        return None
    if folder:
        target = os.path.normpath(os.path.join(folder, clean))
        base = os.path.abspath(folder)
        if not (target == base or target.startswith(base + os.sep)):
            return None
        if not os.path.isfile(target):
            return None
        try:
            with open(target, encoding='utf-8') as handle:
                return handle.read(MAX_TEXT_CHARS + 1)
        except (OSError, UnicodeDecodeError):
            return None
    return None


def _normalize_tokens(raw: Any, allowed: tuple[str, ...], label: str,
                      default: list[str]) -> dict[str, Any]:
    if raw is None:
        return {'ok': True, 'items': list(default)}
    if not isinstance(raw, list):
        return {'ok': False, 'error': f'{label} 必须是数组'}
    if len(raw) > MAX_PERMISSIONS:
        return {'ok': False, 'error': f'{label} 最多 {MAX_PERMISSIONS} 项'}
    items: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            return {'ok': False, 'error': f'{label} 项必须是字符串'}
        token = item.strip().lower()
        if not token:
            continue
        if token not in allowed:
            return {'ok': False,
                    'error': f'{label} 不支持：{item}（允许：{", ".join(allowed)}）'}
        if token not in items:
            items.append(token)
    return {'ok': True, 'items': items}


def _normalize_condition(raw: Any, owner: str,
                         label: str = 'show_if') -> dict[str, Any]:
    """规范化表单字段的联动条件（show_if / disabled_if）✓"""
    if raw is None:
        return {'ok': True, 'condition': None}
    if not isinstance(raw, dict):
        return {'ok': False,
                'error': f'form 字段 {owner} 的 {label} 必须是对象'}
    unknown = [key for key in raw
               if key not in ('field', 'equals', 'not_equals', 'in')]
    if unknown:
        return {'ok': False,
                'error': (f'form 字段 {owner} 的 {label} 不支持：'
                          f'{unknown[0]}')}
    target = _short(raw.get('field'), 41)
    if not target:
        return {'ok': False,
                'error': f'form 字段 {owner} 的 {label} 缺少 field'}
    if target == owner:
        return {'ok': False,
                'error': f'form 字段 {owner} 的 {label} 不能依赖自身'}
    ops = [key for key in CONDITION_OPS if key in raw]
    if len(ops) != 1:
        return {'ok': False,
                'error': (f'form 字段 {owner} 的 {label} 需要且仅需要 '
                          'equals / not_equals / in 之一')}
    op = ops[0]
    condition: dict[str, Any] = {'field': target}
    if op == 'in':
        values = raw.get('in')
        if not isinstance(values, list) or not values:
            return {'ok': False,
                    'error': (f'form 字段 {owner} 的 {label}.in '
                              '必须是非空数组')}
        if len(values) > MAX_CONDITION_VALUES:
            return {'ok': False,
                    'error': (f'form 字段 {owner} 的 {label}.in 最多 '
                              f'{MAX_CONDITION_VALUES} 项')}
        cleaned: list[Any] = []
        for item in values:
            if not isinstance(item, (str, int, float, bool)):
                return {'ok': False,
                        'error': (f'form 字段 {owner} 的 {label}.in '
                                  '只允许标量')}
            cleaned.append(item)
        condition['in'] = cleaned
    else:
        expected = raw.get(op)
        if not isinstance(expected, (str, int, float, bool)):
            return {'ok': False,
                    'error': (f'form 字段 {owner} 的 {label}.{op} '
                              '只允许标量')}
        condition[op] = expected
    return {'ok': True, 'condition': condition}


def _normalize_fields(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, list):
        return {'ok': False, 'error': 'form 面板的 fields 必须是数组'}
    if len(raw) > MAX_FIELDS:
        return {'ok': False, 'error': f'form 面板最多 {MAX_FIELDS} 个字段'}
    fields = []
    seen: set[str] = set()
    pending_conditions: list[tuple[str, str, Any]] = []
    pending_number_refs: list[tuple[str, str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            return {'ok': False, 'error': 'form 字段必须是对象'}
        name = _short(item.get('name'), 41)
        if not ID_RE.match(name):
            return {'ok': False, 'error': f'form 字段名不合法：{item.get("name")}'}
        if name in seen:
            return {'ok': False, 'error': f'form 字段名重复：{name}'}
        seen.add(name)
        label = _short(item.get('label') or name, 61)
        raw_type = _short(item.get('type') or 'text', 20).lower()
        if raw_type not in FORM_TYPES:
            return {'ok': False,
                    'error': f'form 字段 {name} 的 type 不支持：{raw_type}'}
        ftype = 'number' if raw_type == 'integer' else raw_type
        field: dict[str, Any] = {
            'name': name, 'label': label, 'type': ftype,
            'required': bool(item.get('required')),
        }
        if ftype == 'number' and (raw_type == 'integer'
                                   or item.get('integer')):
            field['integer'] = True
        if item.get('secret') or ftype == 'password':
            field['secret'] = True
        if 'remember' in item:
            field['remember'] = bool(item.get('remember'))
        if ftype == 'number':
            if item.get('step') is not None:
                step = item.get('step')
                if isinstance(step, bool) or not isinstance(step, (int, float)) \
                        or step <= 0:
                    return {'ok': False,
                            'error': f'form 字段 {name} 的 step 必须是正数'}
                field['step'] = step
            for key in ('min_field', 'max_field'):
                if item.get(key) is not None:
                    ref = item.get(key)
                    if not isinstance(ref, str) or not ID_RE.match(
                            _short(ref, 41)):
                        return {'ok': False,
                                'error': (f'form 字段 {name} 的 {key} '
                                          '必须是字段名')}
                    pending_number_refs.append((name, key, ref))
            for key in ('min', 'max'):
                if item.get(key) is not None:
                    limit = item.get(key)
                    if isinstance(limit, bool) or not isinstance(
                            limit, (int, float)):
                        return {'ok': False,
                                'error': (f'form 字段 {name} 的 {key} '
                                          '必须是数字')}
                    field[key] = limit
            if 'min' in field and 'max' in field \
                    and field['min'] > field['max']:
                return {'ok': False,
                        'error': f'form 字段 {name} 的 min 不能大于 max'}
        elif ftype in ('text', 'textarea', 'password'):
            for key in ('min_length', 'max_length'):
                if item.get(key) is not None:
                    size = item.get(key)
                    if isinstance(size, bool) or not isinstance(size, int) \
                            or size < 0 or size > 100000:
                        return {'ok': False,
                                'error': (f'form 字段 {name} 的 {key} '
                                          '必须是非负整数')}
                    field[key] = size
            if 'min_length' in field and 'max_length' in field \
                    and field['min_length'] > field['max_length']:
                return {'ok': False,
                        'error': (f'form 字段 {name} 的 min_length '
                                  '不能大于 max_length')}
            if item.get('pattern') is not None:
                pattern = item.get('pattern')
                if not isinstance(pattern, str) or not pattern \
                        or len(pattern) > 200:
                    return {'ok': False,
                            'error': (f'form 字段 {name} 的 pattern '
                                      '必须是 1-200 字符字符串')}
                try:
                    re.compile(pattern)
                except re.error:
                    return {'ok': False,
                            'error': f'form 字段 {name} 的 pattern 不是合法正则'}
                field['pattern'] = pattern
        if item.get('placeholder') is not None:
            field['placeholder'] = _short(item.get('placeholder'), 81)
        if item.get('help') is not None:
            field['help'] = _short(item.get('help'), 200)
        if 'default' in item and item.get('default') is not None:
            default = item.get('default')
            if isinstance(default, (str, int, float, bool)):
                field['default'] = default
        if ftype == 'select':
            options = item.get('options')
            if not isinstance(options, list) or not options:
                return {'ok': False,
                        'error': f'form 字段 {name} 缺少 options'}
            normalized = []
            for option in options[:MAX_SELECT_OPTIONS]:
                if isinstance(option, dict):
                    value = _short(option.get('value'), 100)
                    text = _short(option.get('label') or value, 80)
                else:
                    value = _short(option, 100)
                    text = value
                if value == '' and text == '':
                    continue
                normalized.append({'value': value, 'label': text})
            if not normalized:
                return {'ok': False,
                        'error': f'form 字段 {name} 的 options 为空'}
            field['options'] = normalized
        for condition_key in ('show_if', 'disabled_if', 'required_if'):
            if item.get(condition_key) is not None:
                pending_conditions.append(
                    (name, condition_key, item.get(condition_key)))
        fields.append(field)
    by_name = {field['name']: field for field in fields}
    for name, ref_key, ref in pending_number_refs:
        if ref == name:
            return {'ok': False,
                    'error': f'form 字段 {name} 的 {ref_key} 不能引用自身'}
        target_field = by_name.get(ref)
        if target_field is None:
            return {'ok': False,
                    'error': (f'form 字段 {name} 的 {ref_key} 引用了'
                              f'不存在的字段：{ref}')}
        if target_field.get('type') != 'number':
            return {'ok': False,
                    'error': (f'form 字段 {name} 的 {ref_key} 只能引用'
                              'number 字段')}
        by_name[name][ref_key] = ref
    for name, condition_key, raw_condition in pending_conditions:
        checked = _normalize_condition(raw_condition, name, condition_key)
        if not checked.get('ok'):
            return checked
        condition = checked.get('condition')
        if condition is None:
            continue
        target = str(condition.get('field') or '')
        if target not in seen:
            return {'ok': False,
                    'error': (f'form 字段 {name} 的 {condition_key} 引用了'
                              f'不存在的字段：{target}')}
        by_name[name][condition_key] = condition
    return {'ok': True, 'fields': fields}


def _normalize_panel(raw: Any, files: dict[str, Any] | None,
                     folder: str = '') -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {'ok': False, 'error': 'panel 必须是对象'}
    panel_id = _short(raw.get('id'), 41)
    if not ID_RE.match(panel_id):
        return {'ok': False, 'error': f'panel.id 不合法：{raw.get("id")}'}
    label = _short(raw.get('label'), 61)
    if not label:
        return {'ok': False, 'error': f'panel {panel_id} 缺少 label'}
    fmt = _short(raw.get('format') or 'text', 20).lower()
    if fmt not in FORMATS:
        return {'ok': False, 'error': f'panel {panel_id} 的 format 不支持：{fmt}'}
    panel: dict[str, Any] = {
        'id': panel_id,
        'label': label,
        'title': _short(raw.get('title') or label, 81),
        'format': fmt,
    }
    if fmt in ('text', 'markdown'):
        content = raw.get('content')
        if content is None and raw.get('file'):
            content = _read_panel_file(str(raw.get('file') or ''), files, folder)
            if content is None:
                return {'ok': False,
                        'error': f'panel {panel_id} 的文件不存在或无法读取：'
                                 f'{raw.get("file")}'}
        if content is None:
            content = ''
        text = str(content)
        if len(text) > MAX_TEXT_CHARS:
            text = text[:MAX_TEXT_CHARS]
        panel['content'] = text
    elif fmt == 'kv':
        items = raw.get('items')
        if not isinstance(items, list):
            return {'ok': False, 'error': f'panel {panel_id} 的 items 必须是数组'}
        normalized = []
        for item in items[:MAX_KV_ITEMS]:
            if not isinstance(item, dict):
                continue
            normalized.append({
                'key': _short(item.get('key'), 60),
                'value': _short(item.get('value'), 500),
            })
        panel['items'] = normalized
    elif fmt == 'table':
        columns = raw.get('columns')
        rows = raw.get('rows')
        if not isinstance(columns, list) or not isinstance(rows, list):
            return {'ok': False,
                    'error': f'panel {panel_id} 的 columns / rows 必须是数组'}
        cols = [_short(item, 60) for item in columns[:MAX_TABLE_COLUMNS]]
        out_rows = []
        for row in rows[:MAX_TABLE_ROWS]:
            if not isinstance(row, list):
                continue
            out_rows.append([_short(item, 200)
                             for item in row[:MAX_TABLE_COLUMNS]])
        panel['columns'] = cols
        panel['rows'] = out_rows
    elif fmt == 'form':
        checked_fields = _normalize_fields(raw.get('fields'))
        if not checked_fields.get('ok'):
            return checked_fields
        panel['fields'] = checked_fields['fields']
        panel['remember'] = bool(raw.get('remember'))
    return {'ok': True, 'panel': panel}


def _normalize_command(raw: Any, panel_ids: set[str],
                       permissions: set[str] | None = None
                       ) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {'ok': False, 'error': 'command 必须是对象'}
    cmd_id = _short(raw.get('id'), 41)
    if not ID_RE.match(cmd_id):
        return {'ok': False, 'error': f'command.id 不合法：{raw.get("id")}'}
    label = _short(raw.get('label'), 61)
    if not label:
        return {'ok': False, 'error': f'command {cmd_id} 缺少 label'}
    action = _short(raw.get('action') or '', 20).lower()
    if not action:
        if raw.get('panel'):
            action = 'open_panel'
        elif raw.get('command'):
            action = 'command'
        else:
            action = 'notify'
    if action not in ACTIONS:
        return {'ok': False,
                'error': f'command {cmd_id} 的 action 不支持：{action}'}
    command: dict[str, Any] = {
        'id': cmd_id,
        'label': label,
        'hint': _short(raw.get('hint') or raw.get('title') or '模块命令', 101),
        'action': action,
    }
    if action == 'open_panel':
        if permissions is not None and 'ui' not in permissions:
            return {'ok': False,
                    'error': f'command {cmd_id} 需要 permissions 声明 ui'}
        panel_id = _short(raw.get('panel'), 41)
        if not ID_RE.match(panel_id):
            return {'ok': False,
                    'error': f'command {cmd_id} 缺少合法的 panel'}
        if panel_id not in panel_ids:
            return {'ok': False,
                    'error': f'command {cmd_id} 指向未声明的面板：{panel_id}'}
        command['panel'] = panel_id
    elif action == 'notify':
        if permissions is not None and 'notify' not in permissions:
            return {'ok': False,
                    'error': f'command {cmd_id} 需要 permissions 声明 notify'}
        message = _short(raw.get('message'), MAX_MESSAGE_CHARS + 1)
        if not message:
            return {'ok': False,
                    'error': f'command {cmd_id} 缺少 message'}
        command['message'] = message[:MAX_MESSAGE_CHARS]
        level = _short(raw.get('level') or 'info', 20).lower()
        command['level'] = level if level in LEVELS else 'info'
    else:
        target = _short(raw.get('command'), 61)
        if not COMMAND_RE.match(target):
            return {'ok': False,
                    'error': f'command {cmd_id} 的 command 名称不合法：{target}'}
        payload = raw.get('payload')
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return {'ok': False,
                    'error': f'command {cmd_id} 的 payload 必须是对象'}
        try:
            encoded = json.dumps(payload, ensure_ascii=False)
        except (TypeError, ValueError):
            return {'ok': False,
                    'error': f'command {cmd_id} 的 payload 无法序列化'}
        if len(encoded) > MAX_PAYLOAD_CHARS:
            return {'ok': False,
                    'error': f'command {cmd_id} 的 payload 过长'}
        if target not in SAFE_COMMANDS:
            if permissions is not None and 'command' not in permissions:
                return {'ok': False,
                        'error': (f'command {cmd_id} 调用 {target} 不在白名单，'
                                  '需在 manifest 声明 permissions: ["command"]')}
            command['requires_confirm'] = True
        command['command'] = target
        command['payload'] = payload
    return {'ok': True, 'command': command}


def validate_ui(raw: Any, files: dict[str, Any] | None = None,
                folder: str = '', *,
                permissions: Any = None,
                side_effects: Any = None) -> dict[str, Any]:
    """校验并标准化 manifest.ui；返回 ``{'ok', 'ui'}`` ✓"""
    if raw is None:
        return {'ok': True,
                'ui': {'panels': [], 'commands': [],
                       'permissions': ['ui', 'notify'],
                       'sideEffects': []}}
    if not isinstance(raw, dict):
        return {'ok': False, 'error': 'manifest.ui 必须是对象'}
    raw_perms = permissions if permissions is not None \
        else raw.get('permissions')
    perm_checked = _normalize_tokens(
        raw_perms, PERMISSIONS, 'permissions', ['ui', 'notify'])
    if not perm_checked.get('ok'):
        return perm_checked
    perm_list = list(perm_checked.get('items') or [])
    perm_set = set(perm_list)
    raw_side = side_effects if side_effects is not None \
        else raw.get('sideEffects', raw.get('side_effects'))
    side_declared = raw_side is not None
    side_checked = _normalize_tokens(
        raw_side, SIDE_EFFECTS, 'sideEffects', [])
    if not side_checked.get('ok'):
        return side_checked
    side_list = list(side_checked.get('items') or [])
    raw_panels = raw.get('panels')
    raw_commands = raw.get('commands')
    if raw_panels is None:
        raw_panels = []
    if raw_commands is None:
        raw_commands = []
    if not isinstance(raw_panels, list):
        return {'ok': False, 'error': 'ui.panels 必须是数组'}
    if not isinstance(raw_commands, list):
        return {'ok': False, 'error': 'ui.commands 必须是数组'}
    if len(raw_panels) > MAX_PANELS:
        return {'ok': False, 'error': f'ui.panels 最多 {MAX_PANELS} 个'}
    if len(raw_commands) > MAX_COMMANDS:
        return {'ok': False, 'error': f'ui.commands 最多 {MAX_COMMANDS} 个'}
    panels = []
    seen_panels: set[str] = set()
    for item in raw_panels:
        checked = _normalize_panel(item, files, folder)
        if not checked.get('ok'):
            return checked
        panel = checked['panel']
        if panel['id'] in seen_panels:
            return {'ok': False, 'error': f'panel.id 重复：{panel["id"]}'}
        seen_panels.add(panel['id'])
        panels.append(panel)
    # 第二轮：面板动作 / 表单提交（允许引用本包任意已声明面板）✓
    for index, raw_panel in enumerate(raw_panels):
        if not isinstance(raw_panel, dict):
            continue
        panel = panels[index]
        raw_actions = raw_panel.get('actions')
        if raw_actions is not None:
            if not isinstance(raw_actions, list):
                return {'ok': False,
                        'error': f'panel {panel["id"]} 的 actions 必须是数组'}
            if len(raw_actions) > MAX_PANEL_ACTIONS:
                return {'ok': False,
                        'error': f'panel {panel["id"]} 最多 {MAX_PANEL_ACTIONS} 个动作'}
            actions = []
            action_ids: set[str] = set()
            for ai, raw_action in enumerate(raw_actions):
                if not isinstance(raw_action, dict):
                    return {'ok': False, 'error': 'panel action 必须是对象'}
                patch = dict(raw_action)
                if not patch.get('id'):
                    patch['id'] = f'{panel["id"]}-act{ai}'
                checked_action = _normalize_command(
                    patch, seen_panels, perm_set)
                if not checked_action.get('ok'):
                    return checked_action
                action = checked_action['command']
                if action['id'] in action_ids:
                    return {'ok': False,
                            'error': f'panel action.id 重复：{action["id"]}'}
                action_ids.add(action['id'])
                actions.append(action)
            panel['actions'] = actions
        if panel.get('format') == 'form':
            raw_submit = raw_panel.get('submit')
            if not isinstance(raw_submit, dict):
                return {'ok': False,
                        'error': f'form 面板 {panel["id"]} 缺少 submit'}
            patch = dict(raw_submit)
            if not patch.get('id'):
                patch['id'] = f'{panel["id"]}-submit'
            checked_submit = _normalize_command(
                patch, seen_panels, perm_set)
            if not checked_submit.get('ok'):
                return checked_submit
            panel['submit'] = checked_submit['command']
    commands = []
    seen_commands: set[str] = set()
    for item in raw_commands:
        checked = _normalize_command(item, seen_panels, perm_set)
        if not checked.get('ok'):
            return checked
        command = checked['command']
        if command['id'] in seen_commands:
            return {'ok': False, 'error': f'command.id 重复：{command["id"]}'}
        seen_commands.add(command['id'])
        commands.append(command)

    def _collect_effects(items: list[dict[str, Any]]) -> list[str]:
        effects: list[str] = []
        for command in items:
            action = str(command.get('action') or '')
            if action == 'notify' and 'notify' not in effects:
                effects.append('notify')
            elif action == 'command' and 'command' not in effects:
                effects.append('command')
        return effects

    all_actions: list[dict[str, Any]] = list(commands)
    for panel in panels:
        all_actions.extend(panel.get('actions') or [])
        if isinstance(panel.get('submit'), dict):
            all_actions.append(panel['submit'])
    derived = _collect_effects(all_actions)
    if side_declared:
        missing = [item for item in derived if item not in side_list]
        if missing:
            return {'ok': False,
                    'error': f'sideEffects 缺少需要的声明：{", ".join(missing)}'}
    else:
        side_list = derived
    return {'ok': True, 'ui': {
        'panels': panels, 'commands': commands,
        'permissions': perm_list, 'sideEffects': side_list,
    }}


def _manifest_ui_state(folder: str) -> dict[str, Any]:
    """重新从磁盘读取 manifest.ui（热重载用），同时返回错误原因 ✓"""
    manifest_path = os.path.join(folder, 'manifest.json')
    if not os.path.isfile(manifest_path):
        return {'ok': False, 'error': 'manifest.json 不存在'}
    try:
        with open(manifest_path, encoding='utf-8') as handle:
            manifest = json.load(handle)
    except (OSError, ValueError) as error:
        return {'ok': False, 'error': f'manifest.json 无效：{error}'}
    if not isinstance(manifest, dict):
        return {'ok': False, 'error': 'manifest.json 必须是对象'}
    checked = validate_ui(
        manifest.get('ui'), folder=folder,
        permissions=manifest.get('permissions'),
        side_effects=manifest.get('sideEffects', manifest.get('side_effects')))
    if not checked.get('ok'):
        return {'ok': False,
                'error': str(checked.get('error') or 'manifest.ui 无效')}
    return {'ok': True, 'ui': checked.get('ui')}


def _manifest_ui(folder: str) -> dict[str, Any] | None:
    """重新从磁盘读取 manifest.ui（热重载用）；不可用时返回 None ✓"""
    state = _manifest_ui_state(folder)
    return state.get('ui') if state.get('ok') else None


def list_modules(root: str = '') -> dict[str, Any]:
    """列出所有已安装包的声明式 UI（含 disabled 的包；不执行任何脚本）✓"""
    from . import packages as _pkg
    listed = _pkg.list_packages(root=root)
    modules = []
    for record in listed.get('items') or []:
        folder = str(record.get('path') or '')
        # ★ 优先重读磁盘 manifest（修改后刷新即可热重载），失败才回退安装记录 ✓
        ui_state = _manifest_ui_state(folder) if folder else {
            'ok': False, 'error': '缺少包目录'}
        load_error = ''
        if ui_state.get('ok'):
            ui = ui_state.get('ui')
        else:
            ui = record.get('ui')
            load_error = str(ui_state.get('error') or '')
            if not record.get('exists', True):
                load_error = load_error or '包目录不存在'
        if not isinstance(ui, dict):
            ui = {'panels': [], 'commands': []}
        panels = list(ui.get('panels') or [])
        commands = list(ui.get('commands') or [])
        modules.append({
            'name': str(record.get('name') or ''),
            'type': str(record.get('type') or ''),
            'version': str(record.get('version') or ''),
            'enabled': bool(record.get('enabled', True)),
            'description': str(record.get('description') or ''),
            'panels': panels,
            'commands': commands,
            'permissions': list(ui.get('permissions') or []),
            'sideEffects': list(ui.get('sideEffects') or []),
            'path': folder,
            'source': str(record.get('source') or (
                'installed' if record.get('installed_at') else 'directory')),
            'sha256': str(record.get('sha256') or ''),
            'file_count': len(record.get('files') or []),
            'exists': bool(record.get('exists', True)),
            'load_error': load_error,
        })
    return {'ok': True, 'modules': modules, 'total': len(modules),
            'root': listed.get('root') or ''}


def _registry_from_listed(listed: dict[str, Any]) -> dict[str, Any]:
    panels = []
    commands = []
    enabled_modules = []
    for module in listed.get('modules') or []:
        if not module.get('enabled'):
            continue
        name = str(module.get('name') or '')
        panels_for_module = module.get('panels') or []
        panel_ids = {str(item.get('id') or '') for item in panels_for_module}
        for panel in panels_for_module:
            panels.append({**panel, 'module': name})
        for command in module.get('commands') or []:
            if command.get('action') == 'open_panel' \
                    and str(command.get('panel') or '') not in panel_ids:
                continue
            commands.append({**command, 'module': name})
        enabled_modules.append({
            'name': name,
            'version': str(module.get('version') or ''),
            'type': str(module.get('type') or ''),
            'panels': len(panels_for_module),
            'commands': len(module.get('commands') or []),
            'permissions': list(module.get('permissions') or []),
            'sideEffects': list(module.get('sideEffects') or []),
        })
    return {'ok': True, 'modules': enabled_modules,
            'panels': panels, 'commands': commands}


def module_registry(root: str = '') -> dict[str, Any]:
    """仅启用的包 → 前端可用的 panels / commands 扁平列表 ✓"""
    return _registry_from_listed(list_modules(root=root))


def module_sdk_payload(root: str = '') -> dict[str, Any]:
    listed = list_modules(root=root)
    payload = _registry_from_listed(listed)
    return {'type': 'module_sdk', **payload,
            'all_modules': listed.get('modules') or []}


__all__ = [
    'validate_ui', 'list_modules', 'module_registry', 'module_sdk_payload',
    'MAX_PANELS', 'MAX_COMMANDS', 'PERMISSIONS', 'SIDE_EFFECTS',
    'SAFE_COMMANDS',
]
